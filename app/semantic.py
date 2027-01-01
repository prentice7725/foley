from settings import base, assets, models, source, root
import sys, os, json, sqlite3, re, csv, threading
from pathlib import Path
from functools import lru_cache
import numpy as np, onnxruntime as rt
from tokenizers import Tokenizer


def norm(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)


class Text:
    def __init__(self):
        opts = rt.SessionOptions()
        opts.intra_op_num_threads = 4
        self.tok = Tokenizer.from_file(str(models / "tokenizer.json"))
        self.tok.no_padding()
        self.tok.enable_truncation(max_length=77)
        self.model = rt.InferenceSession(
            str(models / "text_model_quantized.onnx"), opts, providers=["CPUExecutionProvider"]
        )
        self.tr = None

    @lru_cache(maxsize=4000)
    def embed(self, q):
        return norm(
            self.model.run(
                None, {"input_ids": np.array([self.tok.encode(q.lower()).ids], dtype=np.int64)}
            )[0][0]
        )

    @lru_cache(maxsize=300)
    def translate(self, q):
        if not re.search("[가-힣]", q):
            return q
        if self.tr is None:
            import ctranslate2, sentencepiece

            self.sp = sentencepiece.SentencePieceProcessor(model_file=str(models / "ko/source.spm"))
            self.target = sentencepiece.SentencePieceProcessor(
                model_file=str(models / "ko/target.spm")
            )
            self.tr = ctranslate2.Translator(
                str(models / "ko"), device="cpu", compute_type="int8", intra_threads=4
            )
        out = self.tr.translate_batch(
            [self.sp.encode(q, out_type=str) + ["</s>"]], beam_size=4, max_decoding_length=80
        )[0]
        return "".join(out.hypotheses[0]).replace("▁", " ").strip()
