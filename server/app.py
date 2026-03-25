import os
import sqlite3

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from flask_swagger_ui import get_swaggerui_blueprint

from langstats.api.encode import handle_encode, setup_dataset
from langstats.api.pair import handle_pair
from langstats.api.search import handle_search

load_dotenv()


SPEC_PATH = os.path.join(os.path.dirname(__file__), "..", "arch", "api", "openapi.yaml")


def create_app():
    app = Flask(__name__)
    CORS(app)

    # Swagger UI at /docs, spec served from /openapi.yaml
    swagger_bp = get_swaggerui_blueprint(
        "/docs", "/openapi.yaml", config={"app_name": "langstats"},
    )
    app.register_blueprint(swagger_bp, url_prefix="/docs")

    @app.get("/openapi.yaml")
    def openapi_spec():
        return send_from_directory(
            os.path.dirname(os.path.abspath(SPEC_PATH)),
            os.path.basename(SPEC_PATH),
            mimetype="text/yaml",
        )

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

    @app.get("/search")
    def search():
        dataset = request.args.get("dataset")
        lang = request.args.get("lang")
        codes_param = request.args.get("codes")

        if dataset is None or lang is None or codes_param is None:
            return jsonify({"error": "missing required parameter"}), 400

        entry = _get_dataset(dataset, lang)
        if entry is None:
            return jsonify({"error": "dataset not found"}), 404

        dataset_id = entry[0]

        try:
            codes = [int(c) for c in codes_param.split(",")]
        except ValueError:
            return jsonify({"error": "codes must be comma-separated integers"}), 400

        limit = request.args.get("limit", 50, type=int)
        offset = request.args.get("offset", 0, type=int)

        result = handle_search(
            con, dataset_id, codes=codes, limit=limit, offset=offset,
        )
        return jsonify(result)

    # codebook cache shared across /pair requests
    _pair_codebooks = {}

    @app.get("/pair")
    def pair():
        dataset = request.args.get("dataset")
        line = request.args.get("line", type=int)

        if dataset is None or line is None:
            return jsonify({"error": "missing required parameter"}), 400

        result = handle_pair(
            con, dataset=dataset, line=line, codebooks=_pair_codebooks,
        )

        if result["error"] is not None:
            return jsonify({"error": result["error"]}), result["status"]

        return jsonify(result["data"])

    return app
