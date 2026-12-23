import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
from ollama import ResponseError

from jarvis.chat import ChatError, ChatSession, MAX_HISTORY_CHARS, MAX_TURNS
from jarvis.__main__ import run_chat


def reply(text):
    return SimpleNamespace(message=SimpleNamespace(content=text))


class ChatTests(unittest.TestCase):
    def test_warmup_does_not_execute_proposals_or_change_session(self):
        session = ChatSession(client=Mock())
        session.history = [{'role': 'user', 'content': 'existing'}]
        session.pending_tool = ('pending', 1)
        session.warmup()
        self.assertEqual(session.history, [{'role': 'user', 'content': 'existing'}])
        self.assertEqual(session.pending_tool, ('pending', 1))
        self.assertEqual(session.client.chat.call_args.kwargs['options']['num_predict'], 1)
        self.assertEqual(session.client.chat.call_args.kwargs['keep_alive'], '15m')

    def test_cpu_override_applies_to_warmup_and_chat(self):
        client = Mock()
        client.chat.return_value = reply('Hello')
        session = ChatSession(client=client, gpu_layers=0)
        session.warmup()
        session.ask('hello')
        for call in client.chat.call_args_list:
            self.assertEqual(call.kwargs['options']['num_gpu'], 0)

    def setUp(self):
        self.client = Mock()
        self.client.chat.return_value = reply("Hello")
        self.session = ChatSession(client=self.client)

    def test_followup_gets_previous_turn_and_reset_removes_it(self):
        self.session.ask("My name is Mira")
        self.session.ask("What is my name?")
        messages = self.client.chat.call_args.kwargs["messages"]
        self.assertEqual([m["role"] for m in messages], ["system", "user", "assistant", "user"])
        self.assertEqual(messages[1]["content"], "My name is Mira")
        self.session.reset()
        self.session.ask("Fresh start")
        self.assertEqual(len(self.client.chat.call_args.kwargs["messages"]), 2)

    def test_failures_preserve_history_and_allow_retry(self):
        self.session.ask("hello")
        original = list(self.session.history)
        for failure in [ConnectionError(), httpx.ReadTimeout("slow"), ResponseError("missing", 404), ResponseError("busy", 500)]:
            with self.subTest(failure=failure):
                self.client.chat.side_effect = failure
                with self.assertRaises(ChatError):
                    self.session.ask("failed request")
                self.assertEqual(self.session.history, original)
        self.client.chat.side_effect = None
        self.assertEqual(self.session.ask("retry"), "Hello")

    def test_empty_reply_does_not_commit_turn(self):
        self.client.chat.return_value = reply(" ")
        with self.assertRaises(ChatError):
            self.session.ask("hello")
        self.assertEqual(self.session.history, [])

    def test_history_limits_preserve_complete_turns(self):
        for size in [20, 1000]:
            self.session.reset()
            self.client.chat.return_value = reply("a" * size)
            for _ in range(10):
                self.session.ask("u" * size)
            self.assertLessEqual(len(self.session.history), MAX_TURNS * 2)
            self.assertLessEqual(sum(len(m["content"]) for m in self.session.history), MAX_HISTORY_CHARS)
            self.assertEqual([m["role"] for m in self.session.history], ["user", "assistant"] * (len(self.session.history) // 2))

    def test_invalid_input_never_calls_model(self):
        for text in [" ", "x" * 2001]:
            with self.assertRaises(ChatError):
                self.session.ask(text)
        self.client.chat.assert_not_called()

    def test_cli_commands_and_recovery(self):
        session = Mock(model="test")
        session.ask.side_effect = [ChatError("offline"), "ready"]
        output = Mock()
        run_chat(session, read=Mock(side_effect=["", "/help", "/unknown", "hi", "retry", "/reset", "exit"]), write=output)
        self.assertEqual(session.ask.call_count, 2)
        session.reset.assert_called_once()
        self.assertTrue(any("offline" in call.args[0] for call in output.call_args_list))
        output.assert_called_with("Goodbye.")

    def test_eof_and_interrupt_exit_cleanly(self):
        for ending in [EOFError, KeyboardInterrupt]:
            self.assertEqual(run_chat(self.session, read=Mock(side_effect=ending), write=Mock()), 0)


if __name__ == "__main__":
    unittest.main()
