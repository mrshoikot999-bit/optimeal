# OptiMeal
1. index.html already loads api.js.
2. Set API_URL in api.js to your Render URL.
3. Use a NEW database name (old accounts have unhashed passwords).
4. Push to GitHub. Render: build `pip install -r requirements.txt`, start `gunicorn app:app`,
   env vars MONGO_URI, DB_NAME, GEMINI_API_KEY (optional).
5. GitHub: Settings > Pages > Deploy from a branch > main / root.
Demo logins: student@optimeal.edu / admin@optimeal.edu, password demo123.
