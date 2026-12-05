"""Local integration tests for the Sprint 5 wire protocol."""
import socket
import struct
import subprocess
import sys
import time
import unittest
from pathlib import Path

from client import recv_message, send_message


class ReconnectionTests(unittest.TestCase):
    def setUp(self):
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            self.port = probe.getsockname()[1]
        self.server = subprocess.Popen(
            [sys.executable, '-u', '-c',
             'import server; server.RECONNECT_GRACE=2; '
             f'server.TriviaServer({self.port}).run()'],
            cwd=Path(__file__).resolve().parent,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.sockets = []
        deadline = time.monotonic() + 3
        while True:
            try:
                self.connect_socket().close()
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.02)

    def tearDown(self):
        for sock in self.sockets:
            sock.close()
        self.server.terminate()
        self.server.wait(timeout=3)

    def connect_socket(self):
        sock = socket.create_connection(('127.0.0.1', self.port), timeout=3)
        self.sockets.append(sock)
        return sock

    def register(self, alias, token=None):
        sock = self.connect_socket()
        message = {'message_type': 'CONNECT', 'user_alias': alias}
        if token is not None:
            message['resume_token'] = token
        send_message(sock, message)
        return sock

    def receive(self, sock, kind):
        message = recv_message(sock)
        self.assertIsNotNone(message)
        self.assertEqual(message['message_type'], kind, message)
        return message

    def start_match(self):
        p1 = self.register('Arya')
        token1 = self.receive(p1, 'SESSION_TOKEN')['resume_token']
        self.receive(p1, 'LOBBY_WAIT')
        p2 = self.register('Jon')
        token2 = self.receive(p2, 'SESSION_TOKEN')['resume_token']
        for sock in (p1, p2):
            self.receive(sock, 'GAME_START')
            self.receive(sock, 'SEND_QUESTION')
        return p1, p2, token1, token2

    def answer(self, sock, number, option):
        send_message(sock, {'message_type': 'SEND_ANSWER',
                            'question_number': number, 'answer': option})

    def test_resume_score_and_answer_and_reject_hijack(self):
        p1, p2, token1, _ = self.start_match()
        self.answer(p1, 1, 1)
        self.answer(p2, 1, 2)
        for sock in (p1, p2):
            score = self.receive(sock, 'STATE_UPDATE')
            self.assertEqual(score['client_one_score'], 1)
            self.assertEqual(score['client_two_score'], 0)
            self.receive(sock, 'SEND_QUESTION')
        self.answer(p1, 2, 2)
        # Close with a normal TCP EOF after the submitted answer.
        p1.shutdown(socket.SHUT_RDWR)
        p1.close()
        self.assertEqual(self.receive(p2, 'PLAYER_STATUS')['status'],
                         'TEMPORARILY_DISCONNECTED')
        intruder = self.register('Arya', 'wrong-token')
        self.assertEqual(self.receive(intruder, 'ERROR')['error_code'],
                         'INVALID_RESUME_TOKEN')
        p1 = self.register('Arya', token1)
        for sock in (p1, p2):
            self.receive(sock, 'PLAYER_STATUS')
            resumed = self.receive(sock, 'STATE_RESUME')
            self.assertEqual(resumed['question_number'], 2)
            self.assertEqual(resumed['client_one_score'], 1)
            self.assertEqual(resumed['client_two_score'], 0)
            self.assertEqual(resumed['has_answered'], sock is p1)
        self.answer(p1, 2, 2)
        self.assertEqual(self.receive(p1, 'ERROR')['error_code'],
                         'DUPLICATE_ANSWER')
        self.answer(p2, 2, 2)
        for sock in (p1, p2):
            score = self.receive(sock, 'STATE_UPDATE')
            self.assertEqual(score['client_one_score'], 2)
            self.assertEqual(score['client_two_score'], 1)
            self.receive(sock, 'SEND_QUESTION')
        self.answer(p1, 3, 3)
        self.answer(p2, 3, 1)
        for sock in (p1, p2):
            self.receive(sock, 'STATE_UPDATE')
            self.assertEqual(self.receive(sock, 'GAME_OVER')['winner_alias'],
                             'Arya')

    def test_reset_connection_and_resume(self):
        p1, p2, token1, _ = self.start_match()
        p1.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER,
                      struct.pack('ii', 1, 0))
        p1.close()
        self.assertEqual(self.receive(p2, 'PLAYER_STATUS')['status'],
                         'TEMPORARILY_DISCONNECTED')
        p1 = self.register('Arya', token1)
        for sock in (p1, p2):
            self.receive(sock, 'PLAYER_STATUS')
            self.assertEqual(self.receive(sock, 'STATE_RESUME')
                             ['question_number'], 1)

    def test_grace_expiration(self):
        p1, p2, _, _ = self.start_match()
        p1.close()
        self.receive(p2, 'PLAYER_STATUS')
        result = self.receive(p2, 'GAME_OVER')
        self.assertEqual(result['end_reason'], 'FORFEIT')
        self.assertEqual(result['winner_alias'], 'Jon')

    def test_both_disconnected_can_resume(self):
        p1, p2, token1, token2 = self.start_match()
        p1.close()
        self.receive(p2, 'PLAYER_STATUS')
        p2.close()
        time.sleep(0.1)
        p1 = self.register('Arya', token1)
        self.receive(p1, 'PLAYER_STATUS')
        self.assertFalse(self.receive(p1, 'STATE_RESUME')['opponent_connected'])
        p2 = self.register('Jon', token2)
        for sock in (p1, p2):
            self.receive(sock, 'PLAYER_STATUS')
            self.assertTrue(self.receive(sock, 'STATE_RESUME')['opponent_connected'])


if __name__ == '__main__':
    unittest.main()
