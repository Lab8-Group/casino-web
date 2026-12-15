import os
import threading
import unittest

os.environ["DATABASE_URL"] = "sqlite://"
os.environ.setdefault("PASSWORD_PEPPER", "poker-human-test-pepper")

import app as backend


class HumanPokerApiTests(unittest.TestCase):
    def setUp(self):
        backend.poker_tables.clear()
        backend.poker_rooms.clear()
        self.app = backend.create_app({
            "TESTING": True,
            "SECRET_KEY": "poker-human-test-secret",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SEED_DEMO_PLAYER": False,
        })
        self.host = self.app.test_client()
        self.guest = self.app.test_client()
        self.third_player = self.app.test_client()
        self.outsider = self.app.test_client()

        host_signup = self.host.post("/api/auth/signup", json={
            "username": "pokerhost",
            "password": "PokerHost123",
            "display_name": "Poker Host",
        })
        guest_signup = self.guest.post("/api/auth/signup", json={
            "username": "pokerguest",
            "password": "PokerGuest123",
            "display_name": "Poker Guest",
        })
        third_player_signup = self.third_player.post("/api/auth/signup", json={
            "username": "pokerthird",
            "password": "PokerThird123",
            "display_name": "Poker Third",
        })
        outsider_signup = self.outsider.post("/api/auth/signup", json={
            "username": "pokeroutside",
            "password": "PokerOutside123",
            "display_name": "Poker Outside",
        })
        self.assertEqual(host_signup.status_code, 201)
        self.assertEqual(guest_signup.status_code, 201)
        self.assertEqual(third_player_signup.status_code, 201)
        self.assertEqual(outsider_signup.status_code, 201)

    def tearDown(self):
        backend.poker_tables.clear()
        backend.poker_rooms.clear()

    def test_account_locks_allow_different_users_to_proceed_concurrently(self):
        rendezvous = threading.Barrier(2)
        errors = []

        def acquire_account_lock(user_id):
            try:
                with backend.operation_lock(f"user:{user_id}"):
                    rendezvous.wait(timeout=2)
            except Exception as error:
                errors.append(error)

        threads = [
            threading.Thread(target=acquire_account_lock, args=(user_id,))
            for user_id in (101, 202)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=3)

        self.assertFalse(any(thread.is_alive() for thread in threads))
        self.assertEqual(errors, [])

    def test_create_list_and_join_human_table(self):
        create_response = self.host.post("/api/poker/human/create", json={
            "buy_in_cents": 10000,
            "max_players": 3,
        })
        self.assertEqual(create_response.status_code, 200, create_response.get_json())
        created = create_response.get_json()
        room_code = created["room_code"]
        self.assertEqual(created["table"]["waiting"], True)

        lobbies_response = self.guest.get("/api/poker/lobbies")
        self.assertEqual(lobbies_response.status_code, 200)
        lobbies = lobbies_response.get_json()["lobbies"]
        self.assertTrue(any(lobby["room_code"] == room_code for lobby in lobbies))

        join_response = self.guest.post("/api/poker/human/join", json={
            "room_code": room_code,
        })
        self.assertEqual(join_response.status_code, 200, join_response.get_json())
        waiting_table = join_response.get_json()["table"]
        self.assertEqual(waiting_table["waiting"], True)
        self.assertEqual(len(waiting_table["seats"]), 2)

        third_join_response = self.third_player.post("/api/poker/human/join", json={
            "room_code": room_code,
        })
        self.assertEqual(third_join_response.status_code, 200, third_join_response.get_json())
        joined = third_join_response.get_json()["table"]
        self.assertEqual(joined["human_mode"], True)
        self.assertEqual(joined["waiting"], False)
        self.assertEqual(len(joined["seats"]), 3)

        host_state = self.host.get("/api/poker/state").get_json()
        guest_state = self.guest.get("/api/poker/state").get_json()
        third_player_state = self.third_player.get("/api/poker/state").get_json()
        host_seat = next(seat for seat in host_state["table"]["seats"] if seat["is_viewer"])
        guest_seat = next(seat for seat in guest_state["table"]["seats"] if seat["is_viewer"])
        third_seat = next(seat for seat in third_player_state["table"]["seats"] if seat["is_viewer"])
        self.assertEqual(host_seat["name"], "Poker Host")
        self.assertEqual(guest_seat["name"], "Poker Guest")
        self.assertEqual(third_seat["name"], "Poker Third")

    def test_chat_is_shared_with_room_and_only_available_to_seated_players(self):
        created = self.host.post("/api/poker/human/create", json={
            "buy_in_cents": 10000,
            "max_players": 2,
        }).get_json()
        room_code = created["room_code"]
        joined = self.guest.post("/api/poker/human/join", json={
            "room_code": room_code,
        })
        self.assertEqual(joined.status_code, 200)

        send_response = self.guest.post("/api/poker/chat", json={"message": "Good luck!"})
        self.assertEqual(send_response.status_code, 200, send_response.get_json())
        messages = self.host.get("/api/poker/state").get_json()["table"]["chat_messages"]
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["sender"], "Poker Guest")
        self.assertEqual(messages[0]["message"], "Good luck!")

        outsider_response = self.outsider.post("/api/poker/chat", json={"message": "Hello"})
        self.assertEqual(outsider_response.status_code, 404)

        empty_response = self.guest.post("/api/poker/chat", json={"message": "   "})
        long_response = self.guest.post("/api/poker/chat", json={"message": "x" * 301})
        self.assertEqual(empty_response.status_code, 400)
        self.assertEqual(long_response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
