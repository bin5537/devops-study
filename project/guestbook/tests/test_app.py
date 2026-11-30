import unittest

import app as guestbook


class GuestbookTest(unittest.TestCase):
    def setUp(self):
        # 각 테스트 전에 실행 — 메모리 저장소를 비워 테스트끼리 영향을 주지 않게 함
        guestbook.app.config.update(TESTING=True)
        guestbook._memory_entries.clear()
        self.client = guestbook.app.test_client()

    def test_health(self):
        # 1. /healthz 가 200 과 status=ok 를 돌려주는지
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")

    def test_add_and_read(self):
        # 2. 글 하나 등록 후, 조회 결과가 하나이고 내용이 hello 인지
        response = self.client.post("/add", data={"name": "student", "message": "hello"})
        self.assertEqual(response.status_code, 302)
        entries = self.client.get("/api/entries").get_json()
        self.assertEqual(entries["count"], 1)
        self.assertEqual(entries["entries"][0]["message"], "hello")


if __name__ == "__main__":
    unittest.main()
