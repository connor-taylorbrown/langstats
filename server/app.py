import os
import sqlite3

from dotenv import load_dotenv
from flask import Flask, jsonify, request

from langstats.api.encode import handle_encode, setup_dataset

load_dotenv()


def create_app():
    app = Flask(__name__)

    db_path = os.environ["DB_PATH"]
    cache_maxsize = int(os.environ.get("LRU_CACHE_MAXSIZE", "4096"))

    con = sqlite3.connect(db_path, check_same_thread=False)

    # dataset_key -> (dataset_id, codebook, get_continuations)
    _cache = {}

    def _get_dataset(dataset, lang):
        key = (dataset, lang)
        if key not in _cache:
            row = con.execute(
                "SELECT id FROM datasets WHERE archive=? AND lang=?",
                (dataset, lang),
            ).fetchone()
            if row is None:
                return None
            dataset_id = row[0]
            codebook, get_cont = setup_dataset(
                con, dataset_id, cache_maxsize=cache_maxsize,
            )
            _cache[key] = (dataset_id, codebook, get_cont)
        return _cache[key]

    @app.get("/encode")
    def encode():
        dataset = request.args.get("dataset")
        lang = request.args.get("lang")
        input_text = request.args.get("input")

        if dataset is None or lang is None or input_text is None:
            return jsonify({"error": "missing required parameter"}), 400

        entry = _get_dataset(dataset, lang)
        if entry is None:
            return jsonify({"error": "dataset not found"}), 404

        dataset_id, codebook, get_cont = entry

        def _get_cont_for_dataset(ds_id, buffer, s2c):
            return get_cont(ds_id, buffer, s2c)

        result = handle_encode(input_text, codebook, get_cont, dataset_id=dataset_id)

        return jsonify({
            "committed": [
                {
                    "code": c.code,
                    "suffix": c.suffix,
                    "offset": c.offset,
                    "length": c.length,
                }
                for c in result.committed
            ],
            "buffer": {
                "text": result.buffer.text,
                "code": result.buffer.code,
                "offset": result.buffer.offset,
            } if result.buffer is not None else None,
            "continuations": [
                {"code": c.code, "suffix": c.suffix}
                for c in result.continuations
            ],
        })

    return app
