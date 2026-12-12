import os
from flask import Flask, jsonify
from flask_cors import CORS
from games.deck import Deck_OfCards, score_black_hand

app = Flask(__name__)
CORS(app, origins=os.environ.get("FRONTEND_URL", "*"))

@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})

@app.get("/")
def index():
    return jsonify({"message": "Casino API is running", "health": "/api/health"})