import unittest
from unittest.mock import Mock, patch
from io import BytesIO
import json
import codeg_usage


class CodegUsageTests(unittest.TestCase):
    def setUp(self):
        self.handler = Mock(command='GET', headers={})
        self.target = ('127.0.0.1', 3080)

    def serve(self):
        codeg_usage.serve(self.handler, self.target, codeg_usage.BASE)
        return self.handler._send_bytes.call_args.args

    @patch('codeg_usage.http.client.HTTPConnection')
    def test_anonymous(self, conn):
        self.assertEqual(self.serve()[0], 401)
        conn.assert_not_called()

    @patch('codeg_usage.http.client.HTTPConnection')
    def test_invalid_token_never_contacts_hub(self, conn):
        self.handler.headers['Authorization'] = 'Bearer invalid'
        conn.return_value.getresponse.return_value.status = 401
        self.assertEqual(self.serve()[0], 401)
        self.assertEqual(conn.call_count, 1)

    @patch('codeg_usage.http.client.HTTPConnection')
    def test_field_allowlist_and_separate_hub_request(self, conn):
        self.handler.headers['Authorization'] = 'Bearer example'
        auth, hub = Mock(), Mock()
        conn.side_effect = [auth, hub]
        auth.getresponse.return_value.status = 200
        response = BytesIO(b'{"codex_5h_used_percent":0,"private":"secret"}')
        response.status = 200
        hub.getresponse.return_value = response
        status, data, _ = self.serve()
        self.assertEqual(status, 200)
        self.assertEqual(set(json.loads(data)), set(codeg_usage.FIELDS))
        self.assertEqual(json.loads(data)['codex_5h_used_percent'], 0)
        hub.request.assert_called_once_with('GET', '/api/homepage')
