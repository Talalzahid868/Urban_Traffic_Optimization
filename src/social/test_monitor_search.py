import unittest
from unittest.mock import Mock, patch

from twitter_client import TwitterAPIError, TwitterClient


class MonitorSearchTests(unittest.TestCase):
    def test_latest_pages_stop_at_local_limit(self):
        client = TwitterClient.for_blipbird("monitor-secret")
        pages = [
            {"tweets": [{"id": "1"}], "has_next_page": True, "next_cursor": "+a/="},
            {"tweets": [{"id": "2"}, {"id": "3"}], "has_next_page": True, "next_cursor": "b"},
        ]
        with patch.object(client.session, "request") as request:
            request.side_effect = [Mock(status_code=200, json=Mock(return_value=x)) for x in pages]
            self.assertEqual(list(client.search_tweets_iter("blocked", max_results=2)),
                             [{"id": "1"}, {"id": "2"}])
            self.assertEqual(request.call_count, 2)
            for call in request.call_args_list:
                self.assertEqual(call.kwargs["url"], "https://api.blipbird.com/twitter/tweet/advanced_search")
                self.assertEqual(call.kwargs["headers"], {"x-api-key": "monitor-secret"})
                self.assertFalse(call.kwargs["allow_redirects"])
            self.assertEqual(request.call_args.kwargs["params"],
                             {"query": "blocked", "queryType": "Latest", "cursor": "+a/="})

    def test_key_pools_are_independent(self):
        legacy = TwitterClient(["old-1", "old-2"])
        client = TwitterClient.for_blipbird("isolated-secret")
        self.assertEqual(legacy.BASE_URL, "https://api.twitterapi.io")
        self.assertEqual([s.key for s in client.key_states], ["isolated-secret"])
        self.assertNotIn("secret", str(client.get_key_stats()))
        with self.assertRaises(ValueError):
            TwitterClient.for_blipbird(" ")

    def test_invalid_page_and_repeated_empty_page(self):
        client = TwitterClient.for_blipbird("test")
        with patch.object(client, "search_tweets") as search:
            search.return_value = {"tweets": [], "has_next_page": True, "next_cursor": "same"}
            self.assertEqual(list(client.search_tweets_iter("traffic")), [])
            self.assertEqual(search.call_count, 2)
            search.return_value = {"status": "error", "tweets": []}
            with self.assertRaises(TwitterAPIError):
                list(client.search_tweets_iter("traffic"))

    def test_permanent_failure_does_not_retry_or_rotate(self):
        for code in (302, 402, 410):
            client = TwitterClient(["old-1", "old-2"]) if code == 410 else TwitterClient.for_blipbird("test")
            with patch.object(client.session, "request") as request:
                request.return_value = Mock(status_code=code, is_redirect=code == 302)
                with self.assertRaisesRegex(TwitterAPIError, str(code)):
                    list(client.search_tweets_iter("traffic"))
                request.assert_called_once()
