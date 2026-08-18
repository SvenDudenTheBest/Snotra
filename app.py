from flask import Flask, request, redirect, render_template, session, jsonify
from models import *
from database import init_db, get_db
import os
import re
from werkzeug.utils import secure_filename
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'supersecretkey2026'
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# === ФИЛЬТР ДЛЯ @УПОМИНАНИЙ ===
@app.template_filter('mentionize')
def mentionize(text):
    def replace(match):
        username = match.group(1)
        return f'<a href="/profile/0" style="color:#1877f2; text-decoration:none; font-weight:500;">@{username}</a>'
    return re.sub(r'@(\w+)', replace, text)

# === АВТОМАТИЧЕСКАЯ ПЕРЕДАЧА unread_messages и unread_count ВО ВСЕ ШАБЛОНЫ ===
@app.context_processor
def inject_unread_counts():
    if 'user_id' in session:
        return {
            'unread_messages': get_unread_messages_count(session['user_id']),
            'unread_count': get_unread_count(session['user_id'])
        }
    return {
        'unread_messages': 0,
        'unread_count': 0
    }

# === ОСНОВНЫЕ МАРШРУТЫ ===
@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect('/login')
    
    user = get_user_by_id(session['user_id'])
    if user and user['is_banned']:
        session.clear()
        return 'Ваш аккаунт заблокирован!'
    
    feed = get_feed(session['user_id'])
    users = get_all_users()
    stories = get_active_stories()
    
    return render_template('index.html', 
                          feed=feed, 
                          users=users, 
                          user=user,
                          stories=stories,
                          user_liked_post=user_liked_post,
                          get_likes_count=get_likes_count,
                          get_comments=get_comments,
                          get_pinned_post=get_pinned_post)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password'].strip()
        user = get_user(username)
        if user and check_password(user, password):
            if user['is_banned']:
                return 'Ваш аккаунт заблокирован!'
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['status'] = user['status']
            return redirect('/')
        return 'Ошибка входа'
    return render_template('login.html', user=None)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password'].strip()
        if len(password) < 4:
            return 'Пароль должен быть минимум 4 символа'
        create_user(username, password)
        return redirect('/login')
    return render_template('register.html', user=None)

@app.route('/post', methods=['POST'])
def post():
    if 'user_id' in session:
        is_hidden = request.form.get('is_hidden') == '1'
        create_post(session['user_id'], request.form['content'], is_hidden)
    return redirect('/')

@app.route('/comment/<int:post_id>', methods=['POST'])
def comment(post_id):
    if 'user_id' in session:
        add_comment(post_id, session['user_id'], request.form['content'])
    return redirect('/')

@app.route('/like/<int:post_id>')
def like_post(post_id):
    if 'user_id' not in session:
        return redirect('/login')
    toggle_like(session['user_id'], post_id)
    return redirect('/')

@app.route('/follow/<int:user_id>')
def follow_user(user_id):
    if 'user_id' in session:
        follow(session['user_id'], user_id)
    return redirect('/')

@app.route('/unfollow/<int:user_id>')
def unfollow_user(user_id):
    if 'user_id' in session:
        unfollow(session['user_id'], user_id)
    return redirect('/')

@app.route('/profile/<int:user_id>')
def profile(user_id):
    user = get_user_by_id(user_id)
    if not user:
        return 'Пользователь не найден'
    
    current_user = get_user_by_id(session['user_id']) if 'user_id' in session else None
    pinned_post = get_pinned_post(user_id)
    followers_count = get_followers_count(user_id)
    
    return render_template('profile.html', 
                          profile_user=user, 
                          current_user_id=session.get('user_id'),
                          pinned_post=pinned_post,
                          followers_count=followers_count,
                          user=current_user)

@app.route('/profile/edit', methods=['GET', 'POST'])
def edit_profile():
    if 'user_id' not in session:
        return redirect('/login')
    user = get_user_by_id(session['user_id'])
    if request.method == 'POST':
        bio = request.form.get('bio', '').strip()
        city = request.form.get('city', '').strip()
        birth_date = request.form.get('birth_date', '').strip()
        website = request.form.get('website', '').strip()
        nickname_color = request.form.get('nickname_color', '#000000').strip()
        update_profile(session['user_id'], bio, city, birth_date, website, nickname_color)
        return redirect(f'/profile/{session["user_id"]}')
    return render_template('edit_profile.html', user=user)

@app.route('/pin_post/<int:post_id>')
def pin_post_route(post_id):
    if 'user_id' not in session:
        return redirect('/login')
    user = get_user_by_id(session['user_id'])
    if not user['is_premium']:
        return 'Доступно только для Premium-пользователей!'
    pin_post(session['user_id'], post_id)
    return redirect(f'/profile/{session["user_id"]}')

@app.route('/unpin_post')
def unpin_post_route():
    if 'user_id' not in session:
        return redirect('/login')
    user = get_user_by_id(session['user_id'])
    if not user['is_premium']:
        return 'Доступно только для Premium-пользователей!'
    unpin_post(session['user_id'])
    return redirect(f'/profile/{session["user_id"]}')

@app.route('/likers/<int:post_id>')
def likers(post_id):
    if 'user_id' not in session:
        return redirect('/login')
    user = get_user_by_id(session['user_id'])
    if not user['is_premium']:
        return 'Доступно только для Premium-пользователей!'
    likers_list = get_post_likers(post_id)
    return render_template('likers.html', likers=likers_list, post_id=post_id, user=user)

@app.route('/upload_avatar', methods=['POST'])
def upload_avatar():
    if 'user_id' not in session:
        return redirect('/login')
    if 'avatar' not in request.files:
        return 'Файл не выбран'
    file = request.files['avatar']
    if file.filename == '':
        return 'Файл не выбран'
    if file and allowed_file(file.filename):
        filename = f"{session['user_id']}_{secure_filename(file.filename)}"
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        update_avatar(session['user_id'], filename)
    return redirect('/')

# === УВЕДОМЛЕНИЯ ===
@app.route('/notifications')
def notifications():
    if 'user_id' not in session:
        return redirect('/login')
    notifs = get_notifications(session['user_id'])
    mark_all_read(session['user_id'])
    user = get_user_by_id(session['user_id'])
    return render_template('notifications.html', notifications=notifs, user=user)

# === ПОИСК ===
@app.route('/search', methods=['GET', 'POST'])
def search():
    if 'user_id' not in session:
        return redirect('/login')
    query = request.args.get('q', '').strip()
    users = []
    posts = []
    if query:
        users = search_users(query)
        posts = search_posts(query)
    user = get_user_by_id(session['user_id'])
    return render_template('search.html', query=query, users=users, posts=posts, user=user)

# === ПОДПИСКИ ===
@app.route('/followers')
def followers_page():
    if 'user_id' not in session:
        return redirect('/login')
    followers = get_followers(session['user_id'])
    following = get_following(session['user_id'])
    user = get_user_by_id(session['user_id'])
    return render_template('followers.html', followers=followers, following=following, user=user)

# === НАСТРОЙКИ ТЕМЫ ===
@app.route('/set_theme', methods=['POST'])
def set_theme():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    theme = request.json.get('theme', 'light')
    update_theme(session['user_id'], theme)
    return jsonify({'success': True})

# === СТОРИС ===
@app.route('/story/add', methods=['GET', 'POST'])
def add_story():
    if 'user_id' not in session:
        return redirect('/login')
    user = get_user_by_id(session['user_id'])
    if not user['is_premium']:
        return 'Доступно только для Premium-пользователей!'
    if request.method == 'POST':
        text = request.form.get('text', '').strip()
        if 'image' not in request.files or request.files['image'].filename == '':
            return 'Выберите изображение для сторис'
        file = request.files['image']
        if file and allowed_file(file.filename):
            filename = f"story_{session['user_id']}_{int(datetime.now().timestamp())}_{secure_filename(file.filename)}"
            file.save(os.path.join('static/uploads/stories', filename))
            create_story(session['user_id'], filename, text)
            return redirect('/')
    return render_template('add_story.html', user=user)

@app.route('/story/<int:story_id>')
def view_story(story_id):
    if 'user_id' not in session:
        return redirect('/login')
    record_story_view(story_id, session['user_id'])
    db = get_db()
    story = db.execute('SELECT stories.*, users.username, users.avatar FROM stories JOIN users ON stories.user_id = users.id WHERE stories.id = ?', (story_id,)).fetchone()
    db.close()
    if not story:
        return 'Сторис не найдена'
    user = get_user_by_id(session['user_id'])
    return render_template('view_story.html', story=story, user=user)

# === ЛИЧНЫЕ СООБЩЕНИЯ ===
@app.route('/messages')
def messages_list():
    if 'user_id' not in session:
        return redirect('/login')
    db = get_db()
    users = db.execute('''
        SELECT DISTINCT users.* FROM users
        WHERE users.id IN (
            SELECT sender_id FROM messages WHERE receiver_id = ?
            UNION
            SELECT receiver_id FROM messages WHERE sender_id = ?
        )
        AND users.id != ?
    ''', (session['user_id'], session['user_id'], session['user_id'])).fetchall()
    db.close()
    user = get_user_by_id(session['user_id'])
    return render_template('messages.html', users=users, user=user)

@app.route('/messages/<int:user_id>', methods=['GET', 'POST'])
def chat(user_id):
    if 'user_id' not in session:
        return redirect('/login')
    if request.method == 'POST':
        send_message(session['user_id'], user_id, request.form['content'])
    msgs = get_messages(session['user_id'], user_id)
    other_user = get_user_by_id(user_id)
    user = get_user_by_id(session['user_id'])
    return render_template('chat.html', messages=msgs, other_user=other_user, user=user)

# === АДМИН-МАРШРУТЫ ===
@app.route('/admin/panel')
def admin_panel():
    if 'user_id' not in session:
        return redirect('/login')
    user = get_user_by_id(session['user_id'])
    if user['status'] != 'admin':
        return 'Доступ запрещен! Только для администратора.'
    all_users = get_all_users()
    return render_template('admin_panel.html', users=all_users, user=user)

@app.route('/admin/change_status', methods=['POST'])
def change_status():
    if 'user_id' not in session:
        return redirect('/login')
    admin_id = session['user_id']
    user_id = request.form['user_id']
    new_status = request.form['status']
    if change_user_status(admin_id, user_id, new_status):
        return redirect('/admin/panel')
    return 'Ошибка изменения статуса'

@app.route('/admin/ban/<int:user_id>')
def ban_user_route(user_id):
    if 'user_id' not in session:
        return redirect('/login')
    if ban_user(session['user_id'], user_id):
        return redirect('/admin/panel')
    return 'Ошибка бана'

@app.route('/admin/unban/<int:user_id>')
def unban_user_route(user_id):
    if 'user_id' not in session:
        return redirect('/login')
    if unban_user(session['user_id'], user_id):
        return redirect('/admin/panel')
    return 'Ошибка разбана'

@app.route('/admin/delete_post/<int:post_id>')
def delete_post_route(post_id):
    if 'user_id' not in session:
        return redirect('/login')
    if delete_any_post(session['user_id'], post_id):
        return redirect('/')
    return 'Ошибка удаления поста'

@app.route('/admin/toggle_premium/<int:user_id>')
def toggle_premium(user_id):
    if 'user_id' not in session:
        return redirect('/login')
    user = get_user_by_id(session['user_id'])
    if user['status'] != 'admin':
        return 'Доступ запрещён!'
    target = get_user_by_id(user_id)
    new_status = 0 if target['is_premium'] else 1
    set_premium(session['user_id'], user_id, new_status)
    return redirect('/admin/panel')

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')

if __name__ == '__main__':
    os.makedirs('static/uploads', exist_ok=True)
    os.makedirs('static/uploads/stories', exist_ok=True)
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5001)
