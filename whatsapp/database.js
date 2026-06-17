'use strict';

/**
 * database.js — підключення до спільної SQLite бази
 * Та сама БД що використовує Telegram бот і Flask сайт.
 */

const path    = require('path');
const sqlite3 = require('sqlite3').verbose();
require('dotenv').config();

const DB_PATH = process.env.DB_PATH ||
  path.join(__dirname, '..', 'data', 'bookings.db');

// ─── SINGLETON CONNECTION ────────────────────────────────────────────────────
let _db = null;

function getDb() {
  if (_db) return _db;
  _db = new sqlite3.Database(DB_PATH, sqlite3.OPEN_READWRITE, err => {
    if (err) {
      console.error('[DB] ❌ Не вдалось відкрити БД:', DB_PATH, err.message);
      process.exit(1);
    }
    _db.run('PRAGMA foreign_keys = ON');
    _db.run('PRAGMA journal_mode = WAL');
    console.log('[DB] ✅ Підключено до:', DB_PATH);
  });
  return _db;
}

// Зручна обгортка: Promise-based query
function query(sql, params = []) {
  return new Promise((resolve, reject) => {
    getDb().all(sql, params, (err, rows) => {
      if (err) reject(err);
      else resolve(rows || []);
    });
  });
}

function run(sql, params = []) {
  return new Promise((resolve, reject) => {
    getDb().run(sql, params, function (err) {
      if (err) reject(err);
      else resolve({ lastID: this.lastID, changes: this.changes });
    });
  });
}

// ─── BOOKINGS ────────────────────────────────────────────────────────────────

/**
 * Зайняті слоти на дату (status IN RESERVED/PENDING/BOOKED)
 */
function getTakenSlots(date) {
  return query(
    `SELECT time_slot FROM bookings
     WHERE date = ? AND status IN ('RESERVED','PENDING','BOOKED')`,
    [date]
  );
}

/**
 * Усі бронювання на конкретну дату (для адміна)
 */
function getBookingsForDate(date) {
  return query(
    `SELECT id, time_slot, name, phone, comment, status, source, service
     FROM bookings
     WHERE date = ? AND status IN ('RESERVED','PENDING','BOOKED')
     ORDER BY time_slot`,
    [date]
  );
}

/**
 * Створити нове бронювання зі статусом PENDING
 */
async function createBooking(data) {
  const phoneUserId = Number(String(data.phone || '').replace(/\D/g, ''));
  const result = await run(
    `INSERT INTO bookings
       (user_id, username, name, phone, date, time_slot, comment,
        created_at, updated_at, language, source, source_user_id, service, status, client_id)
     VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`,
    [
      data.user_id   || -phoneUserId,
      data.username  || 'whatsapp',
      data.name,
      data.phone,
      data.date,
      data.time_slot,
      data.comment   || null,
      data.created_at,
      data.updated_at,
      data.language  || 'uk',
      data.source    || 'whatsapp',
      data.source_user_id || data.phone,
      data.service   || null,
      data.status    || 'PENDING',
      data.client_id || null,
    ]
  );
  return result.lastID;
}

/**
 * Бронювання що потребують нагадування:
 * - статус BOOKED або PENDING
 * - через 23–25 годин (вікно ±1 год навколо 24 год)
 * - reminded_at IS NULL
 */
function getBookingsNeedingReminder() {
  const now = new Date();
  const from = new Date(now.getTime() + 23 * 60 * 60 * 1000); // +23h
  const to   = new Date(now.getTime() + 25 * 60 * 60 * 1000); // +25h

  // Форматуємо в локальну дату/час для порівняння з TEXT полями
  function isoToDateAndTime(d) {
    return {
      date: d.toISOString().slice(0, 10),
      time: `${String(d.getHours()).padStart(2,'0')}:00`,
    };
  }

  const f = isoToDateAndTime(from);
  const t = isoToDateAndTime(to);

  return query(
    `SELECT id, user_id, name, phone, date, time_slot, comment
     FROM bookings
     WHERE status = 'BOOKED'
       AND reminded_at IS NULL
       AND (
         (date = ? AND time_slot >= ? AND time_slot <= ?)
         OR
         (date > ? AND date = ? AND time_slot <= ?)
       )`,
    [f.date, f.time, t.time, f.date, t.date, t.time]
  );
}

/**
 * Позначити бронювання як «нагадано»
 */
function markReminded(id) {
  return run(
    `UPDATE bookings SET reminded_at = ? WHERE id = ?`,
    [new Date().toISOString(), id]
  );
}

// ─── BLOCKED DAYS ────────────────────────────────────────────────────────────

function getBlockedDates() {
  return query(`SELECT date, reason FROM blocked_days`);
}

function blockDay(date, reason = '') {
  return run(
    `INSERT INTO blocked_days (date, reason, created_at)
     VALUES (?,?,?)
     ON CONFLICT(date) DO UPDATE SET reason = excluded.reason`,
    [date, reason, new Date().toISOString()]
  );
}

function unblockDay(date) {
  return run(`DELETE FROM blocked_days WHERE date = ?`, [date]);
}

function getSetting(key) {
  return query(`SELECT value FROM app_settings WHERE key = ?`, [key])
    .then(rows => rows[0]?.value || null);
}

function getPendingOutboundNotifications() {
  return query(
    `SELECT id, channel, recipient, message
     FROM outbound_notifications
     WHERE channel = 'whatsapp' AND sent_at IS NULL
     ORDER BY id ASC
     LIMIT 50`
  );
}

function markOutboundNotification(id, error = null) {
  return run(
    `UPDATE outbound_notifications
     SET sent_at = ?, error = ?
     WHERE id = ?`,
    [new Date().toISOString(), error, id]
  );
}

// ─── CLIENTS ─────────────────────────────────────────────────────────────────

async function findOrCreateClient(phone, name, language = 'uk', source = 'whatsapp') {
  let row = await query(`SELECT id FROM clients WHERE phone = ?`, [phone]);
  if (row.length) {
    if (name) {
      await run(`UPDATE clients SET name = ?, updated_at = ? WHERE id = ?`,
        [name, new Date().toISOString(), row[0].id]);
    }
    return row[0].id;
  }
  const now = new Date().toISOString();
  const r = await run(
    `INSERT INTO clients (phone, name, language, source, created_at, updated_at)
     VALUES (?,?,?,?,?,?)`,
    [phone, name || '', language, source, now, now]
  );
  return r.lastID;
}

function getClientByPhone(phone) {
  return query(`SELECT * FROM clients WHERE phone = ?`, [phone])
    .then(rows => rows[0] || null);
}

function getClientById(id) {
  return query(`SELECT * FROM clients WHERE id = ?`, [id])
    .then(rows => rows[0] || null);
}

function getClientBookings(clientId, limit = 20) {
  return query(
    `SELECT id, date, time_slot, service, status, created_at
     FROM bookings WHERE client_id = ? ORDER BY created_at DESC LIMIT ?`,
    [clientId, limit]
  );
}

async function updateClientStats(clientId) {
  const rows = await query(
    `SELECT
       COUNT(*) as total_visits,
       SUM(CASE WHEN status = 'BOOKED' THEN 1 ELSE 0 END) as total_booked,
       SUM(CASE WHEN status = 'CANCELED' THEN 1 ELSE 0 END) as total_canceled,
       MIN(date) as first_visit,
       MAX(date) as last_visit
     FROM bookings WHERE client_id = ?`,
    [clientId]
  );
  const s = rows[0];
  if (s && s.total_visits) {
    await run(
      `UPDATE clients SET
         total_visits = ?, total_canceled = ?,
         first_visit_date = ?, last_visit_date = ?,
         updated_at = ?
       WHERE id = ?`,
      [s.total_visits, s.total_canceled,
       s.first_visit, s.last_visit,
       new Date().toISOString(), clientId]
    );
  }
}

function getAllClients(limit = 100) {
  return query(
    `SELECT id, phone, name, language, source,
            total_visits, total_canceled,
            first_visit_date, last_visit_date, notes, tags
     FROM clients ORDER BY last_visit_date DESC LIMIT ?`,
    [limit]
  );
}

// ─── EXPORTS ─────────────────────────────────────────────────────────────────
module.exports = {
  getDb,
  query,
  run,
  getTakenSlots,
  getBookingsForDate,
  createBooking,
  getBookingsNeedingReminder,
  markReminded,
  getBlockedDates,
  blockDay,
  unblockDay,
  getSetting,
  getPendingOutboundNotifications,
  markOutboundNotification,
  findOrCreateClient,
  getClientByPhone,
  getClientById,
  getClientBookings,
  updateClientStats,
  getAllClients,
};
