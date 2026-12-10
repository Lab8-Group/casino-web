import os
from flask import Flask, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app, origins=os.environ.get("FRONTEND_URL", "*"))

@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})