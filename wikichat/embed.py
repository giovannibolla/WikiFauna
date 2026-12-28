"""MiniLM multilingue in ONNX, eseguito in locale sulla CPU."""
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from .config import MODELLO_RICERCA

DIMENSIONE = 384
TOKEN_MASSIMI = 128  # limite con cui il modello e' stato addestrato


class Vettorizzatore:
    def __init__(self, thread: int = 2):
        file_modello = MODELLO_RICERCA / "model_optimized.onnx"
        if not file_modello.exists():
            raise FileNotFoundError(f"Manca il modello di ricerca: {file_modello}")
        opzioni = ort.SessionOptions()
        opzioni.intra_op_num_threads = thread
        self.sessione = ort.InferenceSession(str(file_modello), opzioni, providers=["CPUExecutionProvider"])
        self.ingressi = {i.name for i in self.sessione.get_inputs()}
        self.tokenizer = Tokenizer.from_file(str(MODELLO_RICERCA / "tokenizer.json"))
        self.tokenizer.enable_truncation(TOKEN_MASSIMI)
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")

    def __call__(self, testi: list[str]) -> np.ndarray:
        """Vettori normalizzati (float32): il prodotto scalare e' la similarita' del coseno."""
        codifiche = self.tokenizer.encode_batch(testi)
        ids = np.array([c.ids for c in codifiche], dtype=np.int64)
        maschera = np.array([c.attention_mask for c in codifiche], dtype=np.int64)
        ingressi = {"input_ids": ids, "attention_mask": maschera, "token_type_ids": np.zeros_like(ids)}
        uscita = self.sessione.run(None, {k: v for k, v in ingressi.items() if k in self.ingressi})[0]
        pesi = maschera[..., None].astype(np.float32)
        media = (uscita * pesi).sum(axis=1) / pesi.sum(axis=1)
        return (media / np.linalg.norm(media, axis=1, keepdims=True)).astype(np.float32)
