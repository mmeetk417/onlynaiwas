"""Exercise server maintenance logic against a synthetic tree, without systemd or MySQL."""

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image


class OperationsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        with patch.dict(os.environ, NAI_ROOT=tmp.name, NAI_CONFIG=tmp.name, NAI_DB="sqlite://"):
            from app import audit, backup, publish
            from app.quota import Quota
        self.audit = audit
        self.data = self.root / "data"
        self.meta = self.root / "meta"
        for name in ("private", "receipts", "thumb", "originals", "tmp", "mysql"):
            (self.data / name).mkdir(parents=True, exist_ok=True)
        self.meta.mkdir(exist_ok=True)
        budget = Quota(self.root, self.data / "originals", floor=0)
        self.backup = backup.DeploymentBackup(self.root, self.root, budget)
        self.publisher = publish.InstallerPublisher(self.root, self.data / "tmp", budget)
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.status = self.stack.enter_context(patch.object(backup.subprocess, "run"))
        self.status.return_value.returncode = 3
        self.stack.enter_context(patch.dict(sys.modules, resource=Mock()))
        self.stack.enter_context(patch.object(backup, "usage", side_effect=lambda *paths: [10] * len(paths)))

    def test_initial_archive_and_no_overwrite(self):
        (self.data / "private" / "fixture").write_bytes(b"original")
        with patch.object(self.backup, "_dump", side_effect=lambda file, cap: file.write_bytes(b"SQL")):
            with contextlib.redirect_stdout(io.StringIO()):
                self.backup.run()
            archive, = self.backup.directory.glob("*.tar")
            with tarfile.open(archive) as tar:
                self.assertEqual(tar.extractfile("naiwa.sql").read(), b"SQL")
                self.assertEqual(tar.extractfile("data/private/fixture").read(), b"original")
            with self.assertRaisesRegex(RuntimeError, "existing backup"):
                self.backup.run()
            self.assertEqual(list(self.backup.directory.iterdir()), [archive])

    def test_running_api_blocks_backup(self):
        self.status.return_value.returncode = 0
        with self.assertRaisesRegex(RuntimeError, "Stop"):
            self.backup.run()

    def test_failed_dump_cleans_staging(self):
        def fail(file, cap):
            file.write_bytes(b"partial")
            raise RuntimeError("failed dump")

        with patch.object(self.backup, "_dump", side_effect=fail):
            with self.assertRaisesRegex(RuntimeError, "failed dump"):
                self.backup.run()
        self.assertEqual(list(self.backup.directory.iterdir()), [])

    def test_checked_publish(self):
        digest = hashlib.sha256(b"test").hexdigest()
        self.assertEqual(self.publisher.publish(io.BytesIO(b"test"), digest), 4)
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.publisher.publish(io.BytesIO(b"changed"), digest)
        self.assertEqual(self.publisher.destination.read_bytes(), b"test")
        self.assertEqual(list((self.data / "tmp").iterdir()), [])

    def test_inspect_and_detect_missing_original(self):
        image = io.BytesIO()
        Image.new("RGB", (80, 80), "blue").save(image, format="PNG")
        raw = image.getvalue()
        key = hashlib.sha256(raw).hexdigest()
        original = self.data / "originals" / key
        original.write_bytes(raw)
        info = self.audit.probe(original, self.data / "thumb" / (key + ".webp"))
        row = dict(**info, stableID="fixture", revision="test", sha256=key, bytes=len(raw))
        (self.data / "receipts" / "fixture.json").write_text(json.dumps(row))
        (self.meta / "metadata.json").write_text('{"assets":[]}')
        catalog = Mock(rows={})
        catalog.filters.return_value = {"facets": {}}
        audit = self.audit.ArchiveAudit(catalog, self.meta, self.data)
        self.assertEqual(audit.report()["verified"]["all"]["count"], 1)
        original.unlink()
        self.assertEqual(audit.report()["failures"][0][0], "fixture")
