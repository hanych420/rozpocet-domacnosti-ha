import tempfile
import unittest
import json
import sys
from http.client import HTTPConnection
from io import BytesIO
from pathlib import Path
from threading import Thread

from PIL import Image

import christmas
from server import ChristmasHandler, ChristmasServer


class ChristmasTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        christmas.DB_PATH = str(root / "christmas.db")
        christmas.IMAGE_DIR = str(root / "images")
        christmas.init_db()

    def tearDown(self):
        self.temp.cleanup()

    def test_existing_database_and_photo_are_exported_together(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "haneva_home"))
        try:
            from export_christmas import export
        finally:
            sys.path.pop(0)
        root = Path(self.temp.name)
        data, share = root / "legacy", root / "share"
        data.mkdir()
        share.mkdir()
        christmas.DB_PATH = str(data / "haneva_christmas.db")
        christmas.IMAGE_DIR = str(data / "haneva_christmas_images")
        christmas.init_db()
        wish = self.create_wish()
        christmas.set_reservation(wish["id"], "maminka", True)
        image = BytesIO()
        Image.new("RGB", (100, 100), "green").save(image, "PNG")
        saved = christmas.save_wish_image(wish["id"], "honzicek", "", image.getvalue())

        export(data, share)
        snapshot = share / "haneva-christmas-migration"
        christmas.DB_PATH = str(snapshot / "haneva_christmas.db")
        christmas.IMAGE_DIR = str(snapshot / "haneva_christmas_images")
        with christmas.db() as copy:
            reserved = copy.execute("SELECT reserved_by FROM reservations").fetchone()
            self.assertEqual(reserved["reserved_by"], "maminka")
        photo, mime = christmas.read_image(saved["image_url"].rsplit("/", 1)[-1])
        self.assertEqual(mime, "image/webp")
        self.assertTrue(photo.startswith(b"RIFF"))

    def test_isolated_http_routes(self):
        with ChristmasServer(("127.0.0.1", 0), ChristmasHandler) as server:
            worker = Thread(target=server.serve_forever)
            worker.start()
            client = HTTPConnection(*server.server_address, timeout=3)
            headers = {"Host": "vanoce.haneva.cz", "X-Christmas-User": "honzicek",
                       "Content-Type": "application/json"}
            try:
                for method, path in (("GET", "/domov"), ("HEAD", "/api/domov"),
                                     ("POST", "/api/domov/entity"), ("GET", "/rozpocet/"),
                                     ("GET", "/api/v1/christmas/../domov")):
                    client.request(method, path, headers=headers)
                    response = client.getresponse()
                    self.assertEqual(response.status, 404, (method, path))
                    response.read()

                client.request("GET", "/", headers=headers)
                response = client.getresponse()
                self.assertEqual(response.status, 200)
                self.assertIn("Vánoce u Vaňků", response.read().decode())

                payload = json.dumps({"recipient_key": "honzicek", "title": "Kniha"})
                client.request("POST", "/api/v1/christmas/wishes", payload, headers)
                response = client.getresponse()
                self.assertEqual(response.status, 201)
                self.assertEqual(json.loads(response.read())["wish"]["title"], "Kniha")
            finally:
                client.close()
                server.shutdown()

    def create_wish(self, recipient="honzicek", actor="honzicek"):
        return christmas.save_wish(
            {
                "recipient_key": recipient,
                "title": "Stavebnice",
                "price": "1299,50",
                "desire_level": 1,
                "purchase_url": "https://example.com/darek",
                "notes": "Modrá varianta",
            },
            actor,
        )

    def test_recipient_cannot_see_whether_wish_is_reserved(self):
        wish = self.create_wish()
        own = christmas.state("honzicek")["groups"][3]["wishes"][0]
        self.assertFalse(own["reservation_visible"])
        self.assertNotIn("reservation", own)
        self.assertNotIn("reserved_by", own)

        christmas.set_reservation(wish["id"], "tatinek", True)
        own_after = christmas.state("honzicek")["groups"][3]["wishes"][0]
        self.assertFalse(own_after["reservation_visible"])
        self.assertNotIn("reservation", own_after)
        self.assertNotIn("reserved_by", own_after)

        visible = christmas.state("maminka")["groups"][3]["wishes"][0]
        self.assertEqual(visible["reservation"]["reserved_by"], "tatinek")
        self.assertEqual(visible["reservation"]["reserved_by_name"], "Tatínek")

    def test_user_can_only_add_to_own_list(self):
        with self.assertRaises(PermissionError):
            self.create_wish("maminka", "honzicek")
        with self.assertRaises(PermissionError):
            self.create_wish("rodice", "maminka")
        with self.assertRaises(PermissionError):
            self.create_wish("babicka", "maminka")

    def test_only_own_group_allows_adding(self):
        state = christmas.state("honzicek")
        allowed = [group["key"] for group in state["groups"] if group["can_add"]]
        self.assertEqual(allowed, ["honzicek"])

    def test_user_cannot_move_wish_to_someone_elses_list(self):
        wish = self.create_wish()
        payload = {
            "recipient_key": "maminka",
            "title": "Přesunuté přání",
            "desire_level": 2,
        }
        with self.assertRaises(PermissionError):
            christmas.save_wish(payload, "honzicek", wish["id"])

    def test_only_one_person_can_reserve_a_wish(self):
        wish = self.create_wish()
        christmas.set_reservation(wish["id"], "tatinek", True)
        with self.assertRaises(ValueError):
            christmas.set_reservation(wish["id"], "maminka", True)
        with self.assertRaises(PermissionError):
            christmas.set_reservation(wish["id"], "maminka", False)

    def test_photo_is_normalized_and_removed_with_wish(self):
        wish = self.create_wish()
        source = BytesIO()
        Image.new("RGB", (400, 300), "#b33a36").save(source, "JPEG")
        saved = christmas.save_wish_image(
            wish["id"], "honzicek", "darek.jpg", source.getvalue()
        )
        filename = saved["image_url"].rsplit("/", 1)[-1]
        body, mime = christmas.read_image(filename)
        self.assertEqual(mime, "image/webp")
        self.assertTrue(body.startswith(b"RIFF"))
        self.assertTrue((Path(christmas.IMAGE_DIR) / filename).exists())

        christmas.delete_wish(wish["id"], "honzicek")
        self.assertFalse((Path(christmas.IMAGE_DIR) / filename).exists())


if __name__ == "__main__":
    unittest.main()

