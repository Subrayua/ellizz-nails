'use strict';

/**
 * logger.js — логування в консоль та файл logs/bot.log
 */

const fs   = require('fs');
const path = require('path');

const LOG_DIR  = path.join(__dirname, 'logs');
const LOG_FILE = path.join(LOG_DIR, 'bot.log');

// Створюємо папку якщо не існує
if (!fs.existsSync(LOG_DIR)) fs.mkdirSync(LOG_DIR, { recursive: true });

/**
 * @param {'INFO'|'WARN'|'ERROR'|'BOOKING'|'REMINDER'|'ADMIN'} level
 * @param {string} message
 */
function log(level, message) {
  const ts   = new Date().toISOString();
  const line = `[${ts}] [${level.padEnd(8)}] ${message}`;

  // Консоль
  const colors = {
    INFO:     '\x1b[36m',  // cyan
    WARN:     '\x1b[33m',  // yellow
    ERROR:    '\x1b[31m',  // red
    BOOKING:  '\x1b[32m',  // green
    REMINDER: '\x1b[35m',  // magenta
    ADMIN:    '\x1b[34m',  // blue
  };
  const reset = '\x1b[0m';
  console.log(`${colors[level] || ''}${line}${reset}`);

  // Файл (append)
  fs.appendFile(LOG_FILE, line + '\n', err => {
    if (err) console.error('Logger write error:', err.message);
  });
}

module.exports = { log };
