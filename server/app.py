import os
import sqlite3

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from flask_swagger_ui import get_swaggerui_blueprint

from langstats.api.dataset import Dataset, CachedDataset
from langstats.api.encode import handle_encode
from langstats.api.pair import handle_pair
from langstats.api.search import handle_search
from langstats.api.store import SqliteStore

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

    # Thread safety: a single connection is shared across Flask request threads.
    # SQLite's serialized threading mode makes this safe for concurrent reads,
    # but concurrent writes or long transactions could block.  The API is
    # read-only, so this is acceptable.  For write workloads, switch to a
    # connection-per-request pattern.
    con = sqlite3.connect(db_path, check_same_thread=False)
    store = SqliteStore(con)

    _datasets = {}

    def _get_dataset(dataset, lang):
        key = (dataset, lang)
        if key not in _datasets:
            row = con.execute(
                "SELECT id FROM datasets WHERE archive=? AND lang=?",
                (dataset, lang),
            ).fetchone()
            if row is None:
                return None
            ds = Dataset(
                row[0],
                codebook_fn=store.codebook,
                continuations_fn=store.continuations,
                clusters_fn=store.clusters,
                neighbors_fn=store.neighbors,
                segments_fn=store.segments,
            )
            _datasets[key] = CachedDataset(ds, continuations_maxsize=cache_maxsize)
        return _datasets[key]

    @app.get("/datasets")
    def datasets():
        rows = con.execute(
            "SELECT archive, lang FROM datasets ORDER BY archive, lang"
        ).fetchall()
        return jsonify({
            "datasets": [
                {"archive": r[0], "lang": r[1]}
                for r in rows
            ]
        })

    @app.get("/encode")
    def encode():
        dataset_name = request.args.get("dataset")
        lang = request.args.get("lang")
        input_text = request.args.get("input")

        if dataset_name is None or lang is None or input_text is None:
            return jsonify({"error": "missing required parameter"}), 400

        ds = _get_dataset(dataset_name, lang)
        if ds is None:
            return jsonify({"error": "dataset not found"}), 404

        neighbors_k = request.args.get("neighbors", 5, type=int)
        min_sim = request.args.get("min_sim", 0.3, type=float)

        result = handle_encode(
            input_text, ds, neighbors_k=neighbors_k, min_sim=min_sim,
        )

        def _serialize_neighbors(code):
            entries = result.neighbor_map.get(code, [])
            return [
                {"code": n.code, "suffix": n.suffix, "similarity": n.similarity}
                for n in entries
            ]

        return jsonify({
            "committed": [
                {
                    "code": c.code,
                    "suffix": c.suffix,
                    "offset": c.offset,
                    "length": c.length,
                    "neighbors": _serialize_neighbors(c.code),
                }
                for c in result.committed
            ],
            "buffer": {
                "text": result.buffer.text,
                "code": result.buffer.code,
                "offset": result.buffer.offset,
                "neighbors": _serialize_neighbors(result.buffer.code),
            } if result.buffer is not None else None,
            "continuations": [
                {"code": c.code, "suffix": c.suffix}
                for c in result.continuations
            ],
        })

    @app.get("/search")
    def search():
        dataset_name = request.args.get("dataset")
        lang = request.args.get("lang")
        codes_param = request.args.get("codes")

        if dataset_name is None or lang is None or codes_param is None:
            return jsonify({"error": "missing required parameter"}), 400

        ds = _get_dataset(dataset_name, lang)
        if ds is None:
            return jsonify({"error": "dataset not found"}), 404

        try:
            codes = [int(c) for c in codes_param.split(",")]
        except ValueError:
            return jsonify({"error": "codes must be comma-separated integers"}), 400

        limit = request.args.get("limit", 50, type=int)
        offset = request.args.get("offset", 0, type=int)
        min_sim = request.args.get("min_sim", 1.0, type=float)

        result = handle_search(
            con, ds.dataset_id, codes=codes,
            min_sim=min_sim, limit=limit, offset=offset,
        )
        return jsonify(result)

    @app.get("/pair")
    def pair():
        dataset_name = request.args.get("dataset")
        line = request.args.get("line", type=int)

        if dataset_name is None or line is None:
            return jsonify({"error": "missing required parameter"}), 400

        # Resolve all datasets for this archive
        rows = con.execute(
            "SELECT id, lang FROM datasets WHERE archive=?",
            (dataset_name,),
        ).fetchall()

        if not rows:
            return jsonify({"error": "dataset not found"}), 404

        datasets = {}
        for dataset_id, lang in rows:
            ds = _get_dataset(dataset_name, lang)
            if ds is not None:
                datasets[lang] = ds

        result = handle_pair(datasets=datasets, line=line)

        if result["error"] is not None:
            return jsonify({"error": result["error"]}), result["status"]

        return jsonify(result["data"])

    return app
