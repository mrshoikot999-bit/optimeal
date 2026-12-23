from flask import Flask, request, jsonify, g
from flask_cors import CORS
from werkzeug.security import generate_password_hash as hpw, check_password_hash
from pymongo import MongoClient, ReturnDocument
from dotenv import load_dotenv
from functools import wraps
from datetime import datetime, timezone, timedelta
import os, secrets, time, requests

load_dotenv()
app = Flask(__name__)
CORS(app, origins=os.getenv('ALLOWED_ORIGIN', '*'))
db = MongoClient(os.getenv('MONGO_URI', 'mongodb://localhost:27017'), tz_aware=True)[os.getenv('DB_NAME', 'optimeal')]

def now(): return datetime.now(timezone.utc)
def clock(): return datetime.now(timezone(timedelta(hours=6))).strftime('%I:%M %p')  # Bangladesh time
def new_id(p): return f'{p}-{secrets.token_hex(3).upper()}'
def clean(d): return {k: v for k, v in d.items() if k not in ('_id', 'password', 'readBy', 'hiddenBy')}
def text(v): return str(v or '').replace('<', '').replace('>', '').replace('"', '').strip()[:100]
def fail(msg, code=400): return jsonify(ok=False, error=msg), code
def body(): return request.get_json(silent=True) or {}

def auth(role=None):
    def wrap(f):
        @wraps(f)
        def inner(*a, **k):
            token = request.headers.get('Authorization', '').replace('Bearer ', '')
            s = db.sessions.find_one({'token': token, 'expiresAt': {'$gt': now()}})
            g.user = s and db.users.find_one({'id': s['userId']})
            if not g.user: return fail('Please log in again', 401)
            if role and g.user['role'] != role: return fail('Not allowed', 403)
            return f(*a, **k)
        return inner
    return wrap

def session(user):
    token = secrets.token_urlsafe(32)
    db.sessions.insert_one({'token': token, 'userId': user['id'], 'expiresAt': now() + timedelta(days=7)})
    return jsonify(ok=True, user=clean(user), token=token)

def notify(audience, tag, title):
    db.notifications.insert_one({'id': new_id('N'), 'audience': audience, 'tag': tag, 'title': title, 'time': clock(), 'readBy': [], 'hiddenBy': []})

def live(o):
    left = o['expiresAt'] - time.time()
    if left <= 0 and o.get('demo'):  # demo offers restart so the site never looks empty
        o.update(expiresAt=time.time() + 3600, remainingPortions=o['totalPortions']); left = 3600
        db.offers.replace_one({'_id': o['_id']}, o)
    boost = int(max(0, 3600 - left) // 180) + (5 if o['remainingPortions'] <= 4 else 0)
    return {**clean(o), 'remainingSeconds': max(0, int(left)), 'currentDiscount': min(70, o['baseDiscount'] + boost)}

def seed():
    if not db.users.count_documents({}):
        for uid, name, email, role in [('ICE-2104018', 'Tahmid Hasan', 'student@optimeal.edu', 'student'), ('ADM-KITCHEN-01', 'Prof. Farhana Rahman', 'admin@optimeal.edu', 'admin')]:
            db.users.insert_one({'id': uid, 'name': name, 'email': email, 'role': role, 'password': hpw('demo123'), 'reliability': .95, 'dietary': ['Halal', 'High-Protein'], 'mealsReserved': 42, 'rescueClaimed': 14, 'moneySaved': 1180, 'foodSavedKg': 6.8})
    if not db.meals.count_documents({}):
        rows = [('Chicken Bhuna & Polao Box', 'চিকেন ভুনা ও পোলাও বক্স', '🍗', 'Central Cafeteria', 'Halal,High-Protein,Campus Classic', 640, '38g', 120),
                ('Beef Rezala & Tandoori Roti Combo', 'বিফ রেজালা ও তন্দুরি রুটি', '🥩', 'Central Cafeteria', 'Halal,High-Protein', 710, '44g', 150),
                ('Grilled Fish Fillet & Herb Rice', 'গ্রিলড ফিশ ও হার্ব রাইস', '🐟', 'Engineering Cafe', 'Halal,High-Protein', 520, '36g', 140),
                ('Green Lentil Khichuri & Begun Bhaja', 'মুগ ডালের খিচুড়ি ও বেগুন ভাজা', '🍲', 'Central Cafeteria', 'Halal,Vegan,Campus Classic', 490, '18g', 85),
                ('Vegan Chickpea Curry & Brown Rice Bowl', 'ভেগান চিকপি কারি ও রাইস', '🥗', 'Engineering Cafe', 'Vegan,Halal', 450, '19g', 95),
                ('Morog Polao Royal Quarter Plate', 'মোরগ পোলাও', '🍛', 'Central Cafeteria', 'Halal,High-Protein,Campus Classic', 680, '40g', 135),
                ('Paneer Tikka Masala & Garlic Naan', 'পনির টিক্কা ও নান', '🫓', 'Engineering Cafe', 'Halal,High-Protein', 590, '26g', 125),
                ('Egg Korma & Steamed Basmati Rice', 'ডিম কোরমা ও ভাত', '🥚', 'Engineering Cafe', 'Halal,Campus Classic', 510, '22g', 80)]
        db.meals.insert_many([{'id': f'MEAL-0{i}', 'name': n, 'nameBn': b, 'icon': ic, 'cafeteria': c, 'tags': t.split(','), 'kcal': k, 'protein': p, 'price': pr} for i, (n, b, ic, c, t, k, p, pr) in enumerate(rows, 1)])
        for i, qty, disc in [(2, 7, 45), (3, 4, 40), (5, 9, 50), (4, 2, 55)]:
            m = db.meals.find_one({'id': f'MEAL-0{i}'})
            db.offers.insert_one({'id': f'RSC-10{i}', 'name': m['name'], 'nameBn': m['nameBn'], 'icon': m['icon'], 'category': m['tags'][-1], 'location': m['cafeteria'], 'originalPrice': m['price'], 'baseDiscount': disc, 'totalPortions': qty, 'remainingPortions': qty, 'expiresAt': time.time() + 3600, 'pickupWindow': '4:00 PM - 6:00 PM', 'demo': True})

seed()
POLLS = [('INT-LUNCH-TODAY', 'Today’s Lunch (1:00 PM - 2:30 PM)', 'আজকের দুপুরের খাবার', 'Chicken Bhuna & Polao Box / Green Lentil Khichuri', 8100),
         ('INT-DINNER-TMRW', 'Tomorrow’s Dinner (7:30 PM - 9:00 PM)', 'আগামীকালের রাতের খাবার', 'Beef Rezala Combo / Vegan Curry Bowl', 29700)]

def telemetry():
    yes = db.votes.count_documents({'pollId': POLLS[0][0], 'status': 'YES'})
    no = db.votes.count_documents({'pollId': POLLS[0][0], 'status': 'NO'})
    return {'registered': 1200, 'confirmed': 218 + yes, 'optedOut': 892 + no, 'pending': max(0, 90 - yes - no), 'reliabilityFactor': .42, 'safetyBufferPct': .03}

@app.get('/api/v1/health')
def health():
    db.command('ping'); return jsonify(ok=True)

@app.post('/api/v1/auth/login')
def login():
    b = body(); who = text(b.get('emailOrId'))
    u = db.users.find_one({'$or': [{'email': who.lower()}, {'id': who.upper()}]})
    if not u or u['role'] != b.get('role') or not check_password_hash(u['password'], str(b.get('password', ''))):
        return fail('Invalid email, password or role', 401)
    return session(u)

@app.post('/api/v1/auth/register')
def register():
    b = body(); uid, name, email, pw = text(b.get('campusId')).upper(), text(b.get('name')), text(b.get('email')).lower(), str(b.get('password', ''))
    role = 'admin' if b.get('role') == 'admin' else 'student'
    if not (uid and name and '@' in email and len(pw) >= 6): return fail('Fill in all fields correctly')
    if role == 'admin' and os.getenv('ALLOW_ADMIN_REGISTER') != 'true': return fail('Admin registration is turned off', 403)
    if db.users.find_one({'$or': [{'id': uid}, {'email': email}]}): return fail('ID or email already registered', 409)
    u = {'id': uid, 'name': name, 'email': email, 'role': role, 'password': hpw(pw), 'reliability': .92, 'dietary': [text(x) for x in b.get('dietary') or ['Halal']], 'mealsReserved': 0, 'rescueClaimed': 0, 'moneySaved': 0, 'foodSavedKg': 0}
    db.users.insert_one(u)
    return session(u)

@app.get('/api/v1/sync')
@auth()
def sync():
    me, admin = g.user['id'], g.user['role'] == 'admin'
    mine = {} if admin else {'userId': me}
    def rows(c, q): return [clean(x) for x in db[c].find(q).sort('_id', -1).limit(50)]
    polls = []
    for pid, title, bn, menu, length in POLLS:
        v = db.votes.find_one({'userId': me, 'pollId': pid})
        polls.append({'id': pid, 'mealPeriod': title, 'mealPeriodBn': bn, 'featuredMenu': menu, 'cafeteria': 'Central Cafeteria', 'cutoffSeconds': length - int(time.time()) % length, 'status': v['status'] if v else 'PENDING', 'syncedAt': v['syncedAt'] if v else 'Awaiting your confirmation'})
    tokens = []
    for t in db.tokens.find(mine).sort('_id', -1).limit(30):
        left = max(0, int(t['expiresAt'] - time.time()))
        status = 'EXPIRED' if t['status'] == 'VALID' and not left else t['status']
        tokens.append({**clean(t), 'status': status, 'validSeconds': left})
    notes = [{**clean(n), 'unread': me not in n['readBy']} for n in db.notifications.find({'audience': g.user['role'], 'hiddenBy': {'$ne': me}}).sort('_id', -1).limit(30)]
    return jsonify(ok=True, user=clean(g.user), meals=rows('meals', {})[::-1], intentions=polls, reservations=rows('reservations', mine), rescueOffers=[live(o) for o in db.offers.find().sort('_id', -1)], claimedTokens=tokens, notifications=notes, verificationLogs=rows('logs', {}) if admin else [], demandTelemetry=telemetry())

@app.put('/api/v1/intentions/<pid>')
@auth('student')
def vote(pid):
    s = body().get('status')
    if s not in ('YES', 'NO', 'PENDING') or pid not in [p[0] for p in POLLS]: return fail('Invalid vote')
    db.votes.update_one({'userId': g.user['id'], 'pollId': pid}, {'$set': {'status': s, 'syncedAt': 'Synced with Kitchen at ' + clock()}}, upsert=True)
    return jsonify(ok=True)

@app.post('/api/v1/payments')
@auth('student')
def pay():  # demo only: no real money moves
    b = body(); cash = b.get('method') == 'counter'
    p = {'txnId': new_id('CASH' if cash else 'TXN'), 'method': text(b.get('method')), 'methodLabel': text(b.get('methodLabel')), 'amount': int(b.get('amount', 0)), 'account': text(b.get('account')) or None, 'status': 'PAY_AT_COUNTER' if cash else 'PAID', 'paidAt': clock()}
    db.payments.insert_one({**p, 'userId': g.user['id'], 'used': False})
    return jsonify(ok=True, payment=p)

def use_payment(price):
    return db.payments.find_one_and_update({'txnId': (body().get('payment') or {}).get('txnId'), 'userId': g.user['id'], 'used': False, 'amount': {'$gte': price}}, {'$set': {'used': True}})

@app.post('/api/v1/reservations')
@auth('student')
def reserve():
    m = db.meals.find_one({'id': body().get('mealId')})
    if not m or not use_payment(m['price']): return fail('Meal or payment not valid')
    r = {'id': new_id('RES'), 'userId': g.user['id'], 'mealId': m['id'], 'name': m['name'], 'cafeteria': m['cafeteria'], 'price': m['price'], 'slot': 'Tomorrow, 1:15 PM', 'payment': body()['payment']}
    db.reservations.insert_one(dict(r))
    db.users.update_one({'id': g.user['id']}, {'$inc': {'mealsReserved': 1}})
    return jsonify(ok=True, reservation=r)

@app.post('/api/v1/rescue/<oid>/claim')
@auth('student')
def claim(oid):
    o = db.offers.find_one({'id': oid})
    if not o or o['expiresAt'] <= time.time(): return fail('Sold Out', 409)
    price = round(o['originalPrice'] * (1 - live(o)['currentDiscount'] / 100))
    o = db.offers.find_one_and_update({'id': oid, 'remainingPortions': {'$gt': 0}}, {'$inc': {'remainingPortions': -1}}, return_document=ReturnDocument.AFTER)
    if not o: return fail('Sold Out', 409)
    if not use_payment(price):
        db.offers.update_one({'id': oid}, {'$inc': {'remainingPortions': 1}})
        return fail('Payment not valid')
    pay_info = body()['payment']; paid = pay_info.get('amount', price)
    t = {'tokenId': new_id('OM'), 'userId': g.user['id'], 'itemName': o['name'], 'location': o['location'], 'paidPrice': paid, 'savedAmount': o['originalPrice'] - paid, 'pickupWindow': o['pickupWindow'], 'expiresAt': time.time() + 900, 'status': 'VALID', 'payment': pay_info}
    db.tokens.insert_one(dict(t))
    db.users.update_one({'id': g.user['id']}, {'$inc': {'rescueClaimed': 1, 'moneySaved': t['savedAmount'], 'foodSavedKg': .4}})
    if not o['remainingPortions']: notify('admin', 'Rescue', f"SOLD OUT: {o['name']}")
    return jsonify(ok=True, token={**t, 'validSeconds': 900})

@app.post('/api/v1/rescue')
@auth('admin')
def publish():
    b = body()
    try: price, qty, disc = int(b['originalPrice']), int(b['quantity']), int(b['discount'])
    except (KeyError, ValueError, TypeError): return fail('Numbers required')
    if price <= 0 or qty <= 0 or not 30 <= disc <= 70: return fail('Invalid values')
    o = {'id': new_id('RSC'), 'name': text(b.get('name')), 'nameBn': text(b.get('name')), 'icon': '🍱', 'category': text(b.get('category')), 'location': text(b.get('location')), 'originalPrice': price, 'baseDiscount': disc, 'totalPortions': qty, 'remainingPortions': qty, 'expiresAt': time.time() + 3600, 'pickupWindow': text(b.get('pickupWindow'))}
    db.offers.insert_one(o)
    notify('student', o['category'], f"New Surplus: {o['name']}, {disc}% OFF at {o['location']}!")
    return jsonify(ok=True, offer=live(o))

@app.route('/api/v1/rescue/<oid>', methods=['PATCH', 'DELETE'])
@auth('admin')
def change_offer(oid):
    if request.method == 'DELETE': db.offers.delete_one({'id': oid})
    else: db.offers.update_one({'id': oid}, {'$set': {'remainingPortions': 0, 'demo': False}})
    return jsonify(ok=True)

@app.post('/api/v1/tokens/verify')
@auth('admin')
def verify():
    tid = text(body().get('tokenId')).upper()
    t = db.tokens.find_one_and_update({'tokenId': tid, 'status': 'VALID', 'expiresAt': {'$gt': time.time()}}, {'$set': {'status': 'USED'}})
    outcome = 'VALID'
    if not t:
        t = db.tokens.find_one({'tokenId': tid, 'status': 'USED'}); outcome = 'ALREADY_USED'
    if not t: return jsonify(ok=False, outcome='INVALID', tokenId=tid)
    db.logs.insert_one({'tokenId': tid, 'item': t['itemName'], 'status': outcome, 'time': clock(), 'student': t['userId']})
    if outcome == 'VALID':
        db.users.update_one({'id': t['userId']}, [{'$set': {'reliability': {'$min': [1, {'$add': ['$reliability', .01]}]}}}])
    return jsonify(ok=True, outcome=outcome, token=clean(t))

@app.post('/api/v1/notifications/<action>')
@auth()
def notes(action):
    q = {'audience': g.user['role']}
    if body().get('id'): q['id'] = body()['id']
    db.notifications.update_many(q, {'$addToSet': {'hiddenBy' if action == 'clear' else 'readBy': g.user['id']}})
    return jsonify(ok=True)

@app.post('/api/v1/insights/ask')
@auth('admin')
def ask():
    q, key = str(body().get('prompt', ''))[:500], os.getenv('GEMINI_API_KEY')
    d = telemetry()
    total = round((d['confirmed'] + d['pending'] * .42) * 1.03)
    reply = f"Recommended preparation: {total} portions ({d['confirmed']} confirmed, {d['pending']} pending)."
    if key:
        try:
            model = os.getenv('GEMINI_MODEL', 'gemini-flash-latest')
            r = requests.post(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent', headers={'x-goog-api-key': key}, json={'contents': [{'parts': [{'text': f'You are a campus dining analyst. Data: {d}. Question: {q}'}]}]}, timeout=25)
            r.raise_for_status()
            reply = r.json()['candidates'][0]['content']['parts'][0]['text']
        except Exception:
            reply = 'Gemini is unavailable right now. ' + reply
    return jsonify(ok=True, reply=reply)

if __name__ == '__main__':
    app.run(port=int(os.getenv('PORT', 5000)))
