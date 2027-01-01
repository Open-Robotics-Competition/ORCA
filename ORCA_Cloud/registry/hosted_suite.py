"""End-to-end remote event against a real ASGI server and an isolated registry."""
import asyncio
import json
import tracemalloc
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import uvicorn
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from playwright.sync_api import sync_playwright, expect

from .models import Event, HostedEvent, User, VenueKey
from .hosting import code


@override_settings(DEV_MODE=True)
class RemoteTests(TransactionTestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("host@example.org","ORCA-test-59")
        self.client.force_login(self.admin)

    def initialize(self, game="OVERLOAD"):
        response = self.client.post("/demo/", {"game":game})
        event = Event.objects.get(public_id=response.url.strip("/").split("/")[-1])
        url = reverse("start",args=[event.public_id])
        response = self.client.post(url, {"action":"initialize"})
        self.assertEqual(response.status_code,302)
        return HostedEvent.objects.select_related("event").get(event=event)

    def test_roles_and_lock(self):
        host = self.initialize()
        event = host.event
        self.assertEqual(self.client.post(reverse("connect",args=[event.pk])).status_code,403)
        self.assertFalse(VenueKey.objects.exists())
        other = self.initialize("LIFTOFF")
        self.client.logout()
        for role in ("control","inspection","info"):
            url = reverse("display",args=[event.public_id,role])
            self.assertContains(self.client.get(url),"Event passcode")
            self.assertEqual(self.client.post(url,{"code":"wrong"}).status_code,400)
            self.assertEqual(self.client.post(url,{"code":code(host,role).lower()}).status_code,302)
            self.assertContains(self.client.get(url), "id=\"root\"")
            self.assertContains(self.client.get(reverse("display",args=[other.event.public_id,role])),"Event passcode")
        self.client.force_login(self.admin)
        self.client.post("/demo/", {"game":"OVERLOAD"})
        local = Event.objects.get(source=None)
        local.local_reserved = True
        local.save()
        self.assertEqual(self.client.post(reverse("start",args=[local.public_id]),{"action":"initialize"}).status_code,403)

    @override_settings(DEV_MODE=False)
    def test_official_preparation(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import Entry, RegistrationPolicy
        from .services import create_team, add_robot

        owner = User.objects.create_user("owner@example.org")
        event = Event.objects.create(organizer=owner, approved_by=self.admin,
            name="Official", game="LIFTOFF", date=timezone.localdate())
        now = timezone.now()
        policy = RegistrationPolicy.objects.create(event=event, opens=now-timedelta(days=2),
            closes=now+timedelta(days=1), capacity=4, per_team=4)
        team = create_team(owner,"WAVE","Wave")
        for i in range(5):
            robot = add_robot(owner,team.pk,i,"Wave")
            Entry.objects.create(robot=robot,event=event,status="accepted" if i<4 else "waitlisted")
        url = reverse("start",args=[event.public_id])
        action = {"action":"initialize"}
        self.client.force_login(owner)
        self.assertEqual(self.client.post(url,action).status_code,403)
        policy.closes = now-timedelta(hours=1)
        policy.save()
        self.client.force_login(User.objects.create_user("other@example.org"))
        self.assertEqual(self.client.get(url).status_code,403)
        self.assertEqual(self.client.post(url,action).status_code,403)
        self.client.force_login(owner)
        self.client.post(reverse("connect",args=[event.pk]))
        self.assertTrue(VenueKey.objects.filter(event=event).exists())
        self.assertEqual(self.client.post(url,action).status_code,302)
        self.assertFalse(VenueKey.objects.filter(event=event).exists())
        host = HostedEvent.objects.get(event=event)
        self.assertFalse(host.state["test"])
        self.assertEqual(len(host.state["robots"]),4)
        self.assertEqual(self.client.post(url,action).status_code,403)

    def test_browser(self):
        from .asgi import application
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(application,host="127.0.0.1",port=port,
                                lifespan="off", log_level="warning"))
        thread = threading.Thread(target=server.run,daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            origin = f"http://127.0.0.1:{port}"
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="msedge",headless=True)
                site = browser.new_page()
                site.set_default_timeout(6000)
                site.goto(origin+"/login/")
                site.locator("input[name=username]").fill(self.admin.email)
                site.locator("input[type=password]").fill("ORCA-test-59")
                site.get_by_role("button",name="Log in").click()
                site.get_by_text("Create test event",exact=True).click()
                site.get_by_role("link",name="Start event").click()
                site.get_by_role("button",name="Initialize remote event").click()
                expect(site.get_by_role("link",name="Open Control")).to_be_visible()
                with ThreadPoolExecutor(1) as pool:
                    host = pool.submit(HostedEvent.objects.select_related("event").get).result()
                info_links = []
                def intercept(ws):
                    if not info_links:
                        info_links.append((ws,ws.connect_to_server()))
                def login(role):
                    page = browser.new_page()
                    page.set_default_timeout(6000)
                    if role == "info":
                        page.clock.install()
                        page.route_web_socket("**/ws/**",intercept)
                    page.goto(origin+reverse("display",args=[host.event.public_id,role]))
                    page.get_by_label("Event passcode").fill(code(host,role))
                    page.get_by_role("button",name="Connect").click()
                    return page
                control = login("control")
                control.on("dialog",lambda d:d.accept())
                def click(name):
                    control.get_by_role("button",name=name,exact=True).first.click()
                click("Display access")
                expect(control.locator(".host-invite")).to_have_count(2)
                click("Close")
                info = login("info")
                inspector = login("inspection")
                expect(info.locator(".team-board")).to_be_visible()
                expect(inspector.get_by_text(host.event.name,exact=True).first).to_be_visible()
                click("Mark all as passed")
                click("Generate schedule")
                control.get_by_label("Batches").fill("2")
                control.get_by_label("Iterations").fill("2")
                click("Generate")
                click("Finalize schedule")
                click("Run")
                click("Start match")
                expect(info.locator(".clock")).to_be_visible()
                info_links[0][0].close()
                expect(info.locator(".offline")).to_be_visible()
                info.clock.fast_forward(125000)
                expect(info.locator(".clock")).to_have_text("0:00")
                info.close()
                click("Reset")
                click("Back")
                click("Simulate remaining matches")
                click("Begin Alliance Selection")
                for _ in range(8):
                    pick = control.locator("button.accept:enabled").first.element_handle()
                    pick.click()
                    pick.wait_for_element_state("hidden")
                click("Finalize alliances")
                click("Start bracket")
                click("Simulate remaining matches")
                click("Finalize event")
                expect(control.get_by_text("View results",exact=True)).to_be_visible()
                browser.close()
            host = HostedEvent.objects.select_related("event").get()
            self.assertFalse(host.active)
            self.assertTrue(host.event.published_id)
            before = host.event.published_id
            self.client.post(reverse("start",args=[host.event.public_id]), {"action":"reopen"})
            reopened = HostedEvent.objects.select_related("event").get()
            self.assertNotEqual(code(host,"control"),code(reopened,"control"))
            self.assertFalse(reopened.state["playoff"]["locked"])
            self.assertEqual(reopened.event.published_id,before)
        finally:
            server.should_exit = True
            thread.join(10)


    def test_concurrent_events(self):
        hosts = [self.initialize(game) for game in ("OVERLOAD","LIFTOFF","OVERLOAD")]
        asyncio.run(self.exercise(hosts))
        for host in hosts:
            host.refresh_from_db()
            self.assertTrue(all(r["status"] == "Passed" for r in host.state["robots"]))

    async def exercise(self, hosts):
        from asgiref.testing import ApplicationCommunicator
        from .asgi import application
        from .hosting import signer, cookie_name
        from .remote import rooms

        async def connect(host,role,credential):
            cookie = cookie_name(host,role)+"="+signer(credential,role).sign(credential.generation.hex)
            app = ApplicationCommunicator(application, {
                "type":"websocket","scheme":"ws","path":f"/ws/{host.event.public_id}/{role}/",
                "headers":[(b"host",b"127.0.0.1"),(b"origin",b"http://127.0.0.1"),
                           (b"cookie",cookie.encode())], "query_string":b"", "subprotocols":[]})
            await app.send_input({"type":"websocket.connect"})
            self.assertEqual((await app.receive_output(timeout=10))["type"],"websocket.accept")
            return app

        async def send(app, **command):
            await app.send_input({"type":"websocket.receive","text":json.dumps(command)})

        async def until(app, predicate):
            for _ in range(40):
                raw = (await app.receive_output(timeout=10))["text"]
                state = json.loads(raw)
                if predicate(state):
                    return state,len(raw.encode())
            self.fail("Missing expected update")

        invalid = await connect(hosts[0],"control",hosts[1])
        self.assertEqual((await invalid.receive_output())["code"],4003)
        await invalid.send_input({"type":"websocket.disconnect","code":1000})
        await invalid.wait()
        roles = ["control","control","inspection"]+["info"]*5
        tracemalloc.start()
        cpu = time.process_time()
        start = time.perf_counter()
        clients = await asyncio.gather(*(connect(h,r,h) for h in hosts for r in roles))
        try:
            self.assertEqual(len(rooms),3)
            for i,host in enumerate(hosts):
                group = clients[i*8:i*8+8]
                control,_ = await until(group[0],lambda s:s["controls"]==2)
                self.assertEqual(control["event"]["uid"],host.state["uid"])
                await send(group[-1],action="pass_all")
                await until(group[-1],lambda s:s.get("error")=="Read-only display")
                await send(group[0],action="pass_all",seq=1,
                           **{k:control[k] for k in ("stage","revision","run")})
            sizes = []
            for i,app in enumerate(clients):
                state,n = await until(app,lambda s:s["event"]["robots"][0]["status"]=="Passed")
                self.assertEqual(state["event"]["uid"],hosts[i//8].state["uid"])
                self.assertEqual("hosted" in state,roles[i%8]=="control")
                sizes.append(n)
            async def start_match(i):
                app = clients[i*8]
                state,_ = await until(app,lambda s:s["controls"]==2)
                for seq,action in enumerate(("generate","finalize","run","start"),2):
                    revision = state["revision"]
                    await send(app,action=action,seq=seq,mode="Standard",batches=1,iterations=1,number=1,
                               **{k:state[k] for k in ("stage","revision","run")})
                    state,_ = await until(app,lambda s:s["revision"]>revision)
                state,_ = await until(clients[i*8+3],lambda s:s["stage"]=="running")
                self.assertEqual(state["event"]["uid"],hosts[i].state["uid"])
                self.assertEqual(state["number"],1)

            for app in clients[::8]:
                await send(app,action="sync")
            await asyncio.gather(*(start_match(i) for i in range(3)))
            self.assertTrue(all(room.tournament.match.stage=="running" for room in rooms.values()))
            print(f"24 ASGI clients, connect through match start: {time.perf_counter()-start:.2f}s, "
                  f"{time.process_time()-cpu:.2f}s CPU, {tracemalloc.get_traced_memory()[1]/1e6:.2f} MB "
                  f"peak traced allocations, {sum(sizes)} bytes for one snapshot per client")
        finally:
            tracemalloc.stop()
            for app in clients:
                await app.send_input({"type":"websocket.disconnect","code":1000})
            await asyncio.gather(*(app.wait(timeout=10) for app in clients))
            for room in list(rooms.values()):
                await room.shutdown(1000)

    def test_restart(self):
        from engine import Tournament, generate
        from .remote import SnapshotStore, HostedRoom, RemoteDisplay
        host = self.initialize()
        t = Tournament(store=SnapshotStore(host.state))
        for action in ("pass_all","generate","finalize","run","start"):
            schedule = generate(t.event["robots"],"Standard",1,1,42) if action=="generate" else None
            t.apply(dict(action=action,run=t.match.run,stage=t.match.stage,
                         revision=t.match.revision,number=1),time.monotonic(),schedule)
        async def restart():
            room = HostedRoom(host)
            room.tournament = t
            await room.commit()
            await room.shutdown(1000)
        asyncio.run(restart())
        host.refresh_from_db()
        async def verify():
            room = HostedRoom(host)
            client = RemoteDisplay()
            client.room = room
            self.assertTrue(room.recovering)
            with self.assertRaises(ValueError):
                await client.authenticate({"action":"reset"})
            room.tournament.match.start -= 125
            await client.authenticate({"action":"reset"})
            self.assertEqual(room.tournament.match.stage,"calculating")
            await room.shutdown(1000)
        asyncio.run(verify())
