"""Unit tests for main.py's model rotation and API-error handling.

Run from the project root::

    uv run python -m unittest discover -s tests -v

Regression background (see /tmp/stt_typer.log, 2026-09-28): a TTS-only
model ("gemini-3.8-flash-tts") sat in the STT rotation and the API
answered 400 INVALID_ARGUMENT "Audio input modality is not enabled for
this model". The error handler treated every non-retryable error as
fatal, so one unusable model aborted the whole transcription although
plenty of healthy key/model combinations were left.
"""

import os
import sys
import tempfile
import types as py_types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# main.py parses argv at import time; shield it from the test runner's.
with mock.patch.object(sys, "argv", ["main.py"]):
    import main


# The exact error the Gemini API returned for the TTS model (from the log).
MODALITY_ERROR = (
    "400 INVALID_ARGUMENT. {'error': {'code': 400, 'message': "
    "'Audio input modality is not enabled for this model', "
    "'status': 'INVALID_ARGUMENT'}}"
)


class ModelRotationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="stt_main_test_")

    def test_rotation_excludes_audio_output_only_models(self):
        # TTS models emit audio; they can never transcribe it, so having
        # one in the rotation is a guaranteed 400 every time it comes up.
        for model in main.ModelManager.MODELS:
            self.assertFalse(
                model.endswith("-tts"),
                f"{model} cannot accept audio input and must not be in the rotation",
            )

    def test_model_capability_error_is_recognized(self):
        self.assertTrue(main.is_model_capability_error(MODALITY_ERROR.lower()))
        # Key/auth problems are *not* about the model - rotating models
        # must not be used as a fix for those.
        self.assertFalse(main.is_model_capability_error("api key not valid"))
        self.assertFalse(main.is_model_capability_error("invalid json payload"))


class TranscribeRotationTests(unittest.TestCase):
    """transcribe_audio() must rotate past a model that cannot do STT."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="stt_main_test_")
        self.audio = os.path.join(self.tmp, "recording.wav")
        with open(self.audio, "wb") as f:
            f.write(b"RIFF....WAVEfmt ")

        self.model_manager = main.ModelManager()
        self.model_manager.models = ["gemini-bad", "gemini-good"]
        self.model_manager.current_model = None
        self.model_manager.failed_models = set()

        self.api_key_manager = main.APIKeyManager()
        self.api_key_manager.api_keys = ["test-key"]
        self.api_key_manager.failed_keys = set()
        self.api_key_manager.current_key = None

        class FakeModels:
            def __init__(self):
                self.requested = []

            def generate_content(self, model, contents):
                self.requested.append(model)
                if model == "gemini-bad":
                    raise Exception(MODALITY_ERROR)
                return py_types.SimpleNamespace(text="hello world")

        self.fake_models = FakeModels()
        fake_client = py_types.SimpleNamespace(models=self.fake_models)

        patchers = [
            mock.patch.object(main.ModelManager, "ENV_FILE",
                              os.path.join(self.tmp, ".env")),
            mock.patch.object(main, "model_manager", self.model_manager),
            mock.patch.object(main, "api_key_manager", self.api_key_manager),
            mock.patch.object(main, "genai"),
            mock.patch.object(main, "AUDIO_FILE", self.audio),
            mock.patch.object(main, "CACHE_DIR", self.tmp),
            mock.patch.object(main, "type_text_wayland", return_value=True),
            mock.patch.object(main, "feedback"),
        ]
        for p in patchers:
            p.start()
            self.addCleanup(p.stop)

        # The patched module object still needs the Client factory the
        # code under test calls; point it at our fake.
        main.genai.Client = lambda **kwargs: fake_client

    def test_unusable_model_is_skipped_not_fatal(self):
        # The logged failure: bad model 400s, good model never gets tried.
        self.assertTrue(main.transcribe_audio())
        self.assertEqual(self.fake_models.requested, ["gemini-bad", "gemini-good"])
        self.assertEqual(self.model_manager.failed_models, {"gemini-bad"})

    def test_auth_error_stays_fatal(self):
        # A key/auth problem will fail on every model - no pointless
        # rotation, the transcription must stop right away.
        def raise_auth(model, contents):
            self.fake_models.requested.append(model)
            raise Exception(
                "400 INVALID_ARGUMENT. {'error': {'message': "
                "'API key not valid. Please pass a valid API key.'}}"
            )

        self.fake_models.generate_content = raise_auth
        self.assertFalse(main.transcribe_audio())
        self.assertEqual(self.fake_models.requested, ["gemini-bad"])


if __name__ == "__main__":
    unittest.main()
