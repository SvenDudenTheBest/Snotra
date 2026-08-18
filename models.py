from database import get_db, hash_password
import os
import re
from datetime import datetime, timedelta
from werkzeug.utils import secure_filename

def extract_mentions(text):
    pattern = r'@(\w+)'
    return re.findall(pattern, text)

def create_mentions(post_id, comment_id, text):
    usernames = extract_mentions(text)
    db = get_db()
    for username in usernames:
        user = db.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
        if user:
            if post_id:
                existing = db.execute('SELECT id FROM mentions WHERE post_id = ? AND user_id = ?', 
                                      (post_id, user['id'])).fetchone()
            else:
                existing = db.execute('SELECT id FROM mentions WHERE comment_id = ? AND user_id = ?', 
                                      (comment_id, user['id'])).fetchone()
            
            if not existing:
                db.execute('INSERT INTO mentions (post_id, comment_id, user_id) VALUES (?, ?, ?)',
                           (post_id, comment_id, user['id']))
                if post_id:
                    create_notification(user['id'], None, 'mention', post_id, 'Вас упомянули в посте')
                else:
                    create_notification(user['id'], None, 'mention', comment_id, 'Вас упомянули в комментарии')
    db.commit()
    db.close()

def create_notification(user_id, from_user_id, type, target_id, content=''):
    db = get_db()
    existing = db.execute('''SELECT id FROM notifications 
                             WHERE user_id = ? AND from_user_id = ? AND type = ? AND target_id = ?''',
                          (user_id, from_user_id, type, target_id)).fetchone()
    if not existing:
        db.execute('''INSERT INTO notifications (user_id, from_user_id, type, target_id, content) 
                      VALUES (?, ?, ?, ?, ?)''',
                   (user_id, from_user_id, type, target_id, content))
        db.commit()
    db.close()

def get_notifications(user_id, limit=20):
    db = get_db()
    notifs = db.execute('''
        SELECT notifications.*, users.username, users.avatar 
        FROM notifications
        LEFT JOIN users ON notifications.from_user_id = users.id
        WHERE notifications.user_id = ?
        ORDER BY notifications.created DESC
        LIMIT ?
    ''', (user_id, limit)).fetchall()
    db.close()
    return notifs

def get_unread_count(user_id):
    db = get_db()
    count = db.execute('SELECT COUNT(*) as cnt FROM notifications WHERE user_id = ? AND is_read = 0', 
                       (user_id,)).fetchone()['cnt']
    db.close()
    return count

def mark_all_read(user_id):
    db = get_db()
    db.execute('UPDATE notifications SET is_read = 1 WHERE user_id = ?', (user_id,))
    db.commit()
    db.close()

def create_user(username, password):
    db = get_db()
    count = db.execute('SELECT COUNT(*) as cnt FROM users').fetchone()['cnt']
    status = 'admin' if count == 0 else 'user'
    
    db.execute('INSERT INTO users (username, password, status) VALUES (?, ?, ?)',
               (username, hash_password(password), status))
    db.commit()
    db.close()

def get_user(username):
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
    db.close()
    return user

def get_user_by_id(user_id):
    db = get_db()
    user = db.execute('''SELECT id, username, avatar, status, is_banned, is_premium, 
                                bio, city, birth_date, website, nickname_color, pinned_post_id, theme
                         FROM users WHERE id = ?''', (user_id,)).fetchone()
    db.close()
    return user

def check_password(user, password):
    return user['password'] == hash_password(password)

def get_all_users():
    db = get_db()
    users = db.execute('SELECT id, username, avatar, status, is_banned, is_premium FROM users ORDER BY id').fetchall()
    db.close()
    return users

def update_avatar(user_id, filename):
    db = get_db()
    db.execute('UPDATE users SET avatar = ? WHERE id = ?', (filename, user_id))
    db.commit()
    db.close()

def update_profile(user_id, bio, city, birth_date, website, nickname_color):
    db = get_db()
    db.execute('''UPDATE users SET bio = ?, city = ?, birth_date = ?, website = ?, nickname_color = ? 
                  WHERE id = ?''', (bio, city, birth_date, website, nickname_color, user_id))
    db.commit()
    db.close()

def update_theme(user_id, theme):
    db = get_db()
    db.execute('UPDATE users SET theme = ? WHERE id = ?', (theme, user_id))
    db.commit()
    db.close()

def pin_post(user_id, post_id):
    db = get_db()
    db.execute('UPDATE users SET pinned_post_id = ? WHERE id = ?', (post_id, user_id))
    db.commit()
    db.close()

def unpin_post(user_id):
    db = get_db()
    db.execute('UPDATE users SET pinned_post_id = NULL WHERE id = ?', (user_id,))
    db.commit()
    db.close()

def get_pinned_post(user_id):
    db = get_db()
    post = db.execute('''
        SELECT posts.*, users.username, users.avatar 
        FROM posts 
        JOIN users ON posts.user_id = users.id
        WHERE posts.id = (SELECT pinned_post_id FROM users WHERE id = ?)
    ''', (user_id,)).fetchone()
    db.close()
    return post

# === АДМИН-ФУНКЦИИ ===
def change_user_status(admin_id, user_id, new_status):
    admin = get_user_by_id(admin_id)
    if not admin or admin['status'] != 'admin':
        return False
    target = get_user_by_id(user_id)
    if target['status'] == 'admin':
        return False
    db = get_db()
    db.execute('UPDATE users SET status = ? WHERE id = ?', (new_status, user_id))
    db.commit()
    db.close()
    return True

def ban_user(admin_id, user_id):
    admin = get_user_by_id(admin_id)
    if not admin or admin['status'] != 'admin':
        return False
    target = get_user_by_id(user_id)
    if target['status'] == 'admin':
        return False
    db = get_db()
    db.execute('UPDATE users SET is_banned = 1 WHERE id = ?', (user_id,))
    db.commit()
    db.close()
    return True

def unban_user(admin_id, user_id):
    admin = get_user_by_id(admin_id)
    if not admin or admin['status'] != 'admin':
        return False
    db = get_db()
    db.execute('UPDATE users SET is_banned = 0 WHERE id = ?', (user_id,))
    db.commit()
    db.close()
    return True

def delete_any_post(admin_id, post_id):
    admin = get_user_by_id(admin_id)
    if not admin or admin['status'] not in ('admin', 'moderator'):
        return False
    db = get_db()
    db.execute('DELETE FROM posts WHERE id = ?', (post_id,))
    db.commit()
    db.close()
    return True

def set_premium(admin_id, user_id, premium_status):
    admin = get_user_by_id(admin_id)
    if not admin or admin['status'] != 'admin':
        return False
    db = get_db()
    db.execute('UPDATE users SET is_premium = ? WHERE id = ?', (premium_status, user_id))
    db.commit()
    db.close()
    return True

# === ПОСТЫ (ИСПРАВЛЕНО) ===
def create_post(user_id, content, is_hidden=False):
    db = get_db()
    cursor = db.cursor()
    cursor.execute('INSERT INTO posts (user_id, content, is_hidden) VALUES (?, ?, ?)',
                   (user_id, content, is_hidden))
    post_id = cursor.lastrowid
    db.commit()
    db.close()
    create_mentions(post_id, None, content)
    return post_id

def get_feed(user_id):
    db = get_db()
    user = get_user_by_id(user_id)
    is_prem = user['is_premium'] if user else False
    
    feed = db.execute('''
        SELECT posts.*, users.username, users.avatar, users.status, users.is_premium, users.nickname_color
        FROM posts 
        JOIN users ON posts.user_id = users.id
        WHERE posts.user_id IN (
            SELECT followee_id FROM follows WHERE follower_id = ?
            UNION SELECT ?
        )
        AND users.is_banned = 0
        AND (posts.is_hidden = 0 OR ? = 1)
        ORDER BY posts.created DESC
    ''', (user_id, user_id, is_prem)).fetchall()
    db.close()
    return feed

# === ПОДПИСКИ ===
def follow(follower, followee):
    if follower == followee:
        return
    db = get_db()
    db.execute('INSERT OR IGNORE INTO follows VALUES (?, ?)', (follower, followee))
    db.commit()
    db.close()
    create_notification(followee, follower, 'follow', 0, '')

def unfollow(follower, followee):
    db = get_db()
    db.execute('DELETE FROM follows WHERE follower_id = ? AND followee_id = ?', (follower, followee))
    db.commit()
    db.close()

def get_followers_count(user_id):
    db = get_db()
    count = db.execute('SELECT COUNT(*) as cnt FROM follows WHERE followee_id = ?', (user_id,)).fetchone()['cnt']
    db.close()
    return count

def get_followers(user_id):
    db = get_db()
    followers = db.execute('''
        SELECT users.id, users.username, users.avatar, users.is_premium
        FROM follows
        JOIN users ON follows.follower_id = users.id
        WHERE follows.followee_id = ?
    ''', (user_id,)).fetchall()
    db.close()
    return followers

def get_following(user_id):
    db = get_db()
    following = db.execute('''
        SELECT users.id, users.username, users.avatar, users.is_premium
        FROM follows
        JOIN users ON follows.followee_id = users.id
        WHERE follows.follower_id = ?
    ''', (user_id,)).fetchall()
    db.close()
    return following

# === КОММЕНТАРИИ (ИСПРАВЛЕНО) ===
def add_comment(post_id, user_id, content):
    db = get_db()
    cursor = db.cursor()
    cursor.execute('INSERT INTO comments (post_id, user_id, content) VALUES (?, ?, ?)',
                   (post_id, user_id, content))
    comment_id = cursor.lastrowid
    db.commit()
    db.close()
    create_mentions(None, comment_id, content)
    db = get_db()
    post = db.execute('SELECT user_id FROM posts WHERE id = ?', (post_id,)).fetchone()
    if post and post['user_id'] != user_id:
        create_notification(post['user_id'], user_id, 'comment', post_id, content[:50])
    db.close()
    return comment_id

def get_comments(post_id):
    db = get_db()
    comments = db.execute('''
        SELECT comments.*, users.username, users.avatar, users.is_premium
        FROM comments
        JOIN users ON comments.user_id = users.id
        WHERE post_id = ?
        ORDER BY comments.created ASC
    ''', (post_id,)).fetchall()
    db.close()
    return comments

# === ЛАЙКИ ===
def toggle_like(user_id, post_id):
    db = get_db()
    existing = db.execute('SELECT id FROM likes WHERE user_id = ? AND post_id = ?', 
                          (user_id, post_id)).fetchone()
    if existing:
        db.execute('DELETE FROM likes WHERE user_id = ? AND post_id = ?', (user_id, post_id))
    else:
        db.execute('INSERT INTO likes (user_id, post_id) VALUES (?, ?)', (user_id, post_id))
        post = db.execute('SELECT user_id FROM posts WHERE id = ?', (post_id,)).fetchone()
        if post and post['user_id'] != user_id:
            create_notification(post['user_id'], user_id, 'like', post_id, '')
    db.commit()
    db.close()

def get_likes_count(post_id):
    db = get_db()
    count = db.execute('SELECT COUNT(*) as cnt FROM likes WHERE post_id = ?', (post_id,)).fetchone()['cnt']
    db.close()
    return count

def user_liked_post(user_id, post_id):
    db = get_db()
    liked = db.execute('SELECT id FROM likes WHERE user_id = ? AND post_id = ?', 
                       (user_id, post_id)).fetchone()
    db.close()
    return liked is not None

def get_post_likers(post_id):
    db = get_db()
    users = db.execute('''
        SELECT users.id, users.username, users.avatar, users.is_premium
        FROM likes
        JOIN users ON likes.user_id = users.id
        WHERE likes.post_id = ?
        ORDER BY likes.created DESC
    ''', (post_id,)).fetchall()
    db.close()
    return users

# === ЛИЧНЫЕ СООБЩЕНИЯ ===
def send_message(sender_id, receiver_id, content):
    db = get_db()
    db.execute('INSERT INTO messages (sender_id, receiver_id, content) VALUES (?, ?, ?)',
               (sender_id, receiver_id, content))
    db.commit()
    db.close()
    create_notification(receiver_id, sender_id, 'message', 0, content[:50])

def get_messages(user1_id, user2_id):
    db = get_db()
    msgs = db.execute('''
        SELECT messages.*, users.username as sender_name
        FROM messages
        JOIN users ON messages.sender_id = users.id
        WHERE (sender_id = ? AND receiver_id = ?)
           OR (sender_id = ? AND receiver_id = ?)
        ORDER BY messages.created ASC
    ''', (user1_id, user2_id, user2_id, user1_id)).fetchall()
    db.close()
    return msgs

def get_unread_messages_count(user_id):
    db = get_db()
    count = db.execute('SELECT COUNT(*) as cnt FROM messages WHERE receiver_id = ? AND is_read = 0', 
                       (user_id,)).fetchone()['cnt']
    db.close()
    return count

# === СТОРИС ===
def create_story(user_id, image_filename, text=''):
    db = get_db()
    expires_at = datetime.now() + timedelta(hours=24)
    db.execute('INSERT INTO stories (user_id, image, text, expires_at) VALUES (?, ?, ?, ?)',
               (user_id, image_filename, text, expires_at))
    db.commit()
    db.close()

def get_active_stories():
    db = get_db()
    now = datetime.now()
    stories = db.execute('''
        SELECT stories.*, users.username, users.avatar, users.is_premium
        FROM stories
        JOIN users ON stories.user_id = users.id
        WHERE stories.expires_at > ?
        ORDER BY stories.created DESC
    ''', (now,)).fetchall()
    db.close()
    return stories

def record_story_view(story_id, viewer_id):
    db = get_db()
    db.execute('INSERT OR IGNORE INTO story_views (story_id, viewer_id) VALUES (?, ?)',
               (story_id, viewer_id))
    db.commit()
    db.close()

# === ПОИСК ===
def search_users(query):
    db = get_db()
    users = db.execute('''
        SELECT id, username, avatar, is_premium FROM users 
        WHERE username LIKE ? AND is_banned = 0
        LIMIT 20
    ''', (f'%{query}%',)).fetchall()
    db.close()
    return users

def search_posts(query):
    db = get_db()
    posts = db.execute('''
        SELECT posts.*, users.username, users.avatar, users.is_premium
        FROM posts
        JOIN users ON posts.user_id = users.id
        WHERE posts.content LIKE ? AND users.is_banned = 0
        ORDER BY posts.created DESC
        LIMIT 20
    ''', (f'%{query}%',)).fetchall()
    db.close()
    return posts
