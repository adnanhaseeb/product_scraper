const form = document.getElementById('scrape-form');
const urlInput = document.getElementById('url');
const maxProductsInput = document.getElementById('max-products');
const submitBtn = document.getElementById('submit-btn');
const statusBadge = document.getElementById('status-badge');
const statusText = document.getElementById('status-text');
const resultCount = document.getElementById('result-count');
const savedPath = document.getElementById('saved-path');
const resultList = document.getElementById('result-list');

const apiBase = (window.APP_CONFIG && window.APP_CONFIG.API_BASE) || 'http://127.0.0.1:8000';

function setStatus(kind, text) {
  statusBadge.className = `badge ${kind}`;
  statusBadge.textContent = kind;
  statusText.textContent = text;
}

function createMeta(label, value) {
  const item = document.createElement('span');
  item.className = 'meta';
  item.textContent = `${label}: ${value || 'N/A'}`;
  return item;
}

function renderProducts(products, jsonPath) {
  resultList.innerHTML = '';
  resultCount.textContent = `${products.length} products`;
  savedPath.textContent = jsonPath ? `Saved JSON: ${jsonPath}` : '';

  for (let i = 0; i < products.length; i += 1) {
    const item = products[i];
    const card = document.createElement('article');
    card.className = 'result-item';

    const image = document.createElement('img');
    image.className = 'product-image';
    image.src = item.image || 'https://via.placeholder.com/120x120?text=No+Image';
    image.alt = item.name || 'Product image';
    image.loading = 'lazy';

    const body = document.createElement('div');
    body.className = 'product-body';

    const title = document.createElement('h3');
    title.className = 'name';
    title.textContent = `${i + 1}. ${item.name || '(no name)'}`;

    const meta = document.createElement('div');
    meta.className = 'meta-grid';
    meta.appendChild(createMeta('Price', item.price));
    meta.appendChild(createMeta('Rating', item.rating));
    meta.appendChild(createMeta('Count', item.rating_count));
    meta.appendChild(createMeta('Bought', item.bought_in_past_month));
    meta.appendChild(createMeta('Delivery', item.delivery));
    meta.appendChild(createMeta('Ships to', item.ships_to));
    meta.appendChild(createMeta('ASIN', item.asin));
    meta.appendChild(createMeta('Brand', item.brand));

    const footer = document.createElement('div');
    footer.className = 'product-footer';

    const status = document.createElement('span');
    status.className = 'status';
    status.textContent = 'SCRAPED';

    footer.appendChild(status);

    if (item.url) {
      const link = document.createElement('a');
      link.className = 'product-link';
      link.href = item.url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      link.textContent = 'Open';
      footer.appendChild(link);
    }

    body.appendChild(title);
    body.appendChild(meta);
    body.appendChild(footer);

    card.appendChild(image);
    card.appendChild(body);

    resultList.appendChild(card);
  }
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();

  const url = urlInput.value.trim();
  if (!url) {
    setStatus('error', 'Please enter a URL.');
    return;
  }

  const maxProducts = Number.parseInt(maxProductsInput.value, 10);
  if (Number.isNaN(maxProducts) || maxProducts < 1 || maxProducts > 200) {
    setStatus('error', 'Max Products must be between 1 and 200.');
    return;
  }

  submitBtn.disabled = true;
  setStatus('working', 'Scraping in progress...');
  resultList.innerHTML = '';
  resultCount.textContent = '0 products';
  savedPath.textContent = '';

  try {
    const response = await fetch(`${apiBase}/api/scrape`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        url,
        max_products: maxProducts,
        fast_listing: true
      })
    });

    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.detail || 'Request failed');
    }

    renderProducts(payload.products || [], payload.saved_json_path || '');

    if (payload.success) {
      setStatus('success', `Done. Scraped ${payload.total_products} product(s).`);
    } else {
      setStatus('error', payload.message || 'No products scraped.');
    }
  } catch (error) {
    setStatus('error', `Failed: ${error.message}`);
  } finally {
    submitBtn.disabled = false;
  }
});
