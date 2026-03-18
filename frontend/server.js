const express = require('express');
const path = require('path');

const app = express();
const port = process.env.PORT || 3000;
const apiBase = process.env.API_BASE || 'http://127.0.0.1:8000';

app.use(express.static(path.join(__dirname, 'public')));

app.get('/config.js', (req, res) => {
  res.type('application/javascript');
  res.send(`window.APP_CONFIG = { API_BASE: '${apiBase}' };`);
});

app.get('*', (req, res) => {
  res.sendFile(path.join(__dirname, 'public', 'index.html'));
});

app.listen(port, () => {
  console.log(`Frontend running at http://localhost:${port}`);
  console.log(`Using API base: ${apiBase}`);
});
