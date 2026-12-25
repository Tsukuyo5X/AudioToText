"""Keep native Windows GPU failures outside the UI process."""
import logging
import multiprocessing

from app.stt.compute import ComputeInfo, _enable_rocm_runtime

log = logging.getLogger(__name__)


def _run(pipe, model_id, compute):
    try:
        _enable_rocm_runtime()
        from app.stt.engine import FasterWhisperRecognizer
        model = FasterWhisperRecognizer(model_id, compute)
        pipe.send(model.compute)
        while True:
            request = pipe.recv()
            if request is None:
                return
            audio, language, beam = request
            pipe.send(model.transcribe(audio, language, beam_size=beam))
    except (EOFError, BrokenPipeError):
        return
    except Exception as error:
        pipe.send(RuntimeError(str(error)))
    finally:
        pipe.close()


class IsolatedRecognizer:
    def __init__(self, model_id, compute):
        self.model_id = model_id
        self.cpu = None
        ctx = multiprocessing.get_context("spawn")
        self.pipe, child = ctx.Pipe()
        self.process = ctx.Process(target=_run, args=(child, model_id, compute), daemon=True)
        self.process.start()
        child.close()
        try:
            self.compute = self._receive()
            log.info("Speech worker ready on %s", self.compute.label)
        except (OSError, EOFError, RuntimeError):
            self._fallback()

    def _receive(self):
        if not self.pipe.poll(120):
            raise TimeoutError("GPU response timed out")
        value = self.pipe.recv()
        if isinstance(value, RuntimeError):
            raise value
        return value

    def _fallback(self):
        from app.stt.engine import FasterWhisperRecognizer
        log.exception("Speech worker failed, retrying on CPU")
        self.close()
        info = ComputeInfo("cpu", "cpu", "int8", "CPU (GPU unavailable)", "faster-whisper", "ct2")
        self.cpu = FasterWhisperRecognizer(self.model_id, info)
        self.compute = self.cpu.compute

    def transcribe(self, audio, language, *, beam_size):
        if self.cpu is None:
            try:
                self.pipe.send((audio, language, beam_size))
                return self._receive()
            except (OSError, EOFError, RuntimeError):
                self._fallback()
        return self.cpu.transcribe(audio, language, beam_size=beam_size)

    def close(self):
        if self.cpu:
            self.cpu.close()
        if self.pipe.closed:
            return
        try:
            self.pipe.send(None)
        except OSError:
            pass
        self.pipe.close()
        self.process.join(2)
        if self.process.is_alive():
            self.process.terminate()
            self.process.join(2)
