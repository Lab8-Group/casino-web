# Backend — Royal Flush Casino API

Flask app factory with Flask-Login sessions, SQLAlchemy 2 models, and the
blackjack engine.

```powershell
python -m pip install -r requirements.txt
python app.py                 # http://127.0.0.1:5000
flask --app app reset-db      # drop and reseed demo accounts
```

Environment variables are listed in `.env.example`. Without `DATABASE_URL` the
app uses SQLite at `instance/casino.db`.

Production start command:

```bash
gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60
```
