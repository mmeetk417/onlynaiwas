"""Regression checks for worker dispatch and request isolation, with no provider I/O."""

import os
import tempfile
import unittest
from unittest.mock import Mock, patch


class DispatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        env = dict(NAI_ROOT=tmp.name, NAI_CONFIG=tmp.name, NAI_DB="sqlite://")
        with patch.dict(os.environ, env):
            from app import video, services
        cls.video = video
        cls.services = services

    def setUp(self):
        self.db = Mock()
        self.provider = Mock()
        self.encoder = Mock()
        self.jobs = self.video.Jobs(self.provider, self.encoder)

    def row(self, state, **extra):
        return self.video.Row(
            id="job-test", owner="local",
            data=dict(params={"mode": "gif"}, state=state, refs=[], **extra),
        )

    def test_local_dispatch_uses_injected_codec(self):
        job = self.row("排队")
        self.encoder.run.return_value = self.video.Row(id="file-output", data={"frames": 7})
        self.jobs.step(self.db, job)
        self.encoder.run.assert_called_once_with(self.db, "local", {"mode": "gif"})
        self.assertEqual(job.data["state"], "完成")
        self.assertEqual(job.data["refs"], ["file-output"])
        self.assertEqual(self.db.commit.call_count, 2)
        self.assertEqual(self.provider.mock_calls, [])

    def test_stopped_states_are_noops(self):
        for state in ["完成", "失败", "待恢复", "提交状态未知", "转码待重试"]:
            job = self.row(state, remote="old")
            self.jobs.step(self.db, job)
            self.assertEqual(job.data["state"], state)
        self.assertEqual(self.db.mock_calls + self.provider.mock_calls + self.encoder.mock_calls, [])

    def test_poll_never_resubmits(self):
        job = self.row("已受理", remote="old", created=self.video.now(), tries=6)
        self.provider.query.side_effect = TimeoutError
        self.jobs.step(self.db, job)
        self.jobs.step(self.db, job)
        self.provider.query.assert_called_once_with("old")
        self.provider.submit.assert_not_called()
        self.assertEqual(job.data["state"], "待恢复")

    def test_incompatible_model_is_not_forwarded(self):
        job = self.row("等待上传", price={"provider": "legacy"})
        self.jobs.step(self.db, job)
        self.assertEqual(job.data["state"], "待恢复")
        self.assertEqual(self.provider.mock_calls, [])

    def test_file_requests_keep_separate_owners(self):
        a = self.services.FileService(self.db, self.video.Row(owner="alice"))
        b = self.services.FileService(self.db, self.video.Row(owner="bob"))
        with patch.object(self.services, "locate", return_value={}) as locate:
            a.info("file-1")
            b.info("file-1")
            a.info("file-2")
            self.assertEqual([c.args[1] for c in locate.call_args_list], ["alice", "bob", "alice"])
