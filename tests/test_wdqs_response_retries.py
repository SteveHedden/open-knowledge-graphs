"""Transient bad bodies share the bounded HTTP retry budget; no partial data."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import fetch_data


def response(body, status=200):
    result = requests.Response()
    result.status_code = status
    result._content = body.encode()
    return result


class ResponseRetries(unittest.TestCase):
    def test_truncated_success_retries_and_returns_only_complete_rows(self):
        rows = [{'item': {'type': 'uri', 'value': 'http://www.wikidata.org/entity/Q1'}}]
        session = Mock()
        session.post.side_effect = [response('{"results":{"bindings":['),
                                   response(json.dumps({'results': {'bindings': rows}}))]
        with patch.object(fetch_data.time, 'sleep') as sleep:
            self.assertEqual(fetch_data.run_wdqs_query(session, 'query', 'test'), rows)
        self.assertEqual(session.post.call_count, 2)
        sleep.assert_called_once_with(float(fetch_data.BASE_BACKOFF_SECONDS))

    def test_repeated_invalid_bodies_exhaust_budget_without_leaking_body(self):
        session = Mock()
        session.post.side_effect = [response('private response body') for _ in range(4)]
        with patch.object(fetch_data.time, 'sleep') as sleep, \
             self.assertLogs(level='WARNING') as logs:
            with self.assertRaisesRegex(fetch_data.WDQSError, 'malformed JSON response after retries'):
                fetch_data.run_wdqs_query(session, 'query', 'test')
        self.assertEqual(session.post.call_count, fetch_data.MAX_REQUEST_ATTEMPTS)
        self.assertEqual(sleep.call_args_list, [call(float(fetch_data.BASE_BACKOFF_SECONDS * 2**i)) for i in range(3)])
        self.assertNotIn('private response body', '\n'.join(logs.output))

    def test_http_and_decode_failures_share_one_budget(self):
        session = Mock()
        session.post.side_effect = [response('', 503), response('bad'), response('', 429), response('bad')]
        with patch.object(fetch_data.time, 'sleep'):
            with self.assertRaisesRegex(fetch_data.WDQSError, 'after retries'):
                fetch_data.run_wdqs_query(session, 'query', 'test')
        self.assertEqual(session.post.call_count, 4)

    def test_valid_json_with_wrong_structure_is_not_retried(self):
        session = Mock()
        session.post.return_value = response('{"error":"invalid request"}')
        with patch.object(fetch_data.time, 'sleep') as sleep:
            with self.assertRaisesRegex(fetch_data.WDQSError, 'response structure'):
                fetch_data.run_wdqs_query(session, 'query', 'test')
        self.assertEqual(session.post.call_count, 1)
        sleep.assert_not_called()

    def test_nonretryable_http_error_is_not_reclassified_as_decode_failure(self):
        session = Mock()
        session.post.return_value = response('bad request', 400)
        with patch.object(fetch_data.time, 'sleep') as sleep:
            with self.assertRaisesRegex(fetch_data.WDQSError, 'HTTP 400'):
                fetch_data.run_wdqs_query(session, 'query', 'test')
        self.assertEqual(session.post.call_count, 1)
        sleep.assert_not_called()


if __name__ == '__main__':
    unittest.main()
