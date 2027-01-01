import asyncio
import json
import tempfile
import unittest
from uuid import uuid4
from pathlib import Path

from engine import events
from rooms import Host
from publication import preview, Staging, Conflict


async def send(client, action, **args):
    snapshot = client.snapshot()
    await client.send(dict(action=action, **args,
                           **{k:snapshot[k] for k in ("stage","run","revision")}))


class CloudTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = 0
        self.host = Host(self.root, lambda: self.now)
        self.addAsyncCleanup(self.host.close)
        self.grants = {}
        self.keys = []
        for game in ("LIFTOFF", "OVERLOAD"):
            key = self.host.provision(dict(game=game, name="Private Event", date="2026-12-31",
                                           eventId="same", description="Private Notes"))
            self.keys.append(key)
            self.grants[key] = {"operate","inspect","view","publish"}
        self.a, self.b = self.keys
        self.x, self.y = [self.host.connect(k,self.grants,"control") for k in self.keys]
        for client in (self.x, self.y):
            await send(client, "roster", robots=[
                dict(id=f"A-{i}", team="Private Team", name="Secret") for i in range(4)])

    async def schedule(self, c):
        await send(c, "pass_all")
        await send(c, "generate", mode="Standard", batches=1, iterations=1)
        await send(c, "finalize")
        await send(c, "run", number=1)
        await send(c, "start")

    async def test_concurrent_clocks_and_recovery(self):
        await asyncio.gather(self.schedule(self.x), self.schedule(self.y))
        audience = self.host.connect(self.b, self.grants, "info")
        audience.snapshot()
        self.now = 2
        await asyncio.wait_for(audience.updated.wait(), 2)
        self.assertEqual(audience.snapshot()["stage"], "running")
        await send(self.x,"set",side="red",key="goal",value=5)
        self.assertFalse(audience.updated.is_set())
        self.assertEqual(self.y.snapshot()["game"], "OVERLOAD")
        await send(self.y, "reset")
        self.x.disconnect()
        self.now = 123
        x = self.host.connect(self.a,self.grants,"control")
        self.assertEqual(x.snapshot()["stage"], "calculating")
        self.assertEqual(self.y.snapshot()["stage"], "preview")
        await send(self.y,"start")
        await self.host.close()
        for key in self.keys:
            self.host.resume(key)
            state = self.host.connect(key,self.grants,"control").snapshot()
            self.assertEqual(state["stage"], "calculating")
            self.assertEqual(state["scores"]["red"]["total"], 15 if key == self.a else 0)
        with self.assertRaises(ValueError):
            self.host.resume(self.a)

    async def test_permissions_and_inspections(self):
        with self.assertRaises(PermissionError):
            self.host.connect(self.b,{self.a:{"operate"}},"control")
        with self.assertRaises(PermissionError):
            await send(self.host.connect(self.a,self.grants,"info"),"pass_all")
        with self.assertRaises(PermissionError):
            await send(self.x,"close")
        with self.assertRaises(ValueError):
            await self.y.send(dict(self.x.snapshot(), action="pass_all"))
        self.host.connect(self.a,self.grants,"control")
        self.assertEqual(self.x.snapshot()["controls"],2)
        self.assertEqual(self.y.snapshot()["controls"],1)
        i,j = [self.host.connect(k,self.grants,"inspection") for k in self.keys]
        def reserve(c):
            return dict(action="begin_inspection",id="A-0",uid=c.snapshot()["event"]["uid"])
        with self.assertRaises(ValueError):
            await j.send(reserve(i))
        await i.send(reserve(i))
        await j.send(reserve(j))
        other = self.host.connect(self.a,self.grants,"inspection")
        with self.assertRaises(ValueError):
            await other.send(reserve(other))
        i.disconnect()
        await other.send(reserve(other))
        self.assertEqual(j.snapshot()["inspecting"],"A-0")

    async def official(self):
        c = self.x
        await self.schedule(c)
        self.now += 125
        await send(c,"save")
        await send(c,"select_alliances")
        for _ in range(2):
            await send(c,"accept",robot=c.snapshot()["event"]["playoff"]["available"][0])
        await send(c,"finalize_alliances")
        await send(c,"configure",kind="single",extended=False,bronze=False)
        await send(c,"start_bracket")
        for goals in (0, 1):
            await send(c,"run",number="F1")
            await send(c,"start")
            self.now += 125
            await send(c,"set",side="red",key="goal",value=goals)
            await send(c,"save")
        await send(c,"lock")
        return json.loads(json.dumps(events.backup(self.host.rooms[self.a].t.event)))

    async def test_projection(self):
        bundle = await self.official()
        original = json.dumps(bundle)
        result = preview(bundle)
        self.assertEqual(json.dumps(bundle),original)
        self.assertEqual([r["label"] for r in result["eliminations"][0]["history"]],["F1-1","F1-2"])
        for field in ("Private","Secret","status","checks","uid","eventId"):
            self.assertNotIn(field,json.dumps(result))
        for value in (True, None, 0):
            with self.assertRaises(ValueError):
                preview(dict(bundle,event=dict(bundle["event"],test=value)))
        bundle["event"]["playoff"]["locked"] = False
        with self.assertRaises(ValueError):
            preview(bundle)
        bundle["event"]["playoff"]["locked"] = True
        bundle["event"]["schedule"][0]["red"] = [1,1]
        with self.assertRaises(ValueError):
            preview(bundle)

    async def test_retries_and_corrections(self):
        bundle = await self.official()
        path = self.root / "staging.sqlite3"
        request = uuid4()
        s = Staging(path)
        try:
            with self.assertRaises(PermissionError):
                s.stage(self.b,{self.a:{"publish"}},request,0,bundle)
            self.assertEqual(s.stage(self.a,self.grants,request,0,bundle),1)
        finally:
            s.db.close()
        s = Staging(path)
        self.addCleanup(s.db.close)
        self.assertEqual(s.stage(self.a,self.grants,request,0,bundle),1)
        bundle["event"]["playoff"]["history"]["F1"][-1]["scores"]["red"]["goal"] = 5
        for nonce in (request,uuid4()):
            with self.assertRaises(Conflict):
                s.stage(self.a,self.grants,nonce,0,bundle)
        self.assertEqual(s.stage(self.a,self.grants,uuid4(),1,bundle),2)
