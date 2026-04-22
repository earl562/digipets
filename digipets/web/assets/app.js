const state = {
  payload: null,
  filtered: [],
  selectedLineageId: null,
};

const el = {
  totalLineages: document.querySelector('#total-lineages'),
  totalForms: document.querySelector('#total-forms'),
  activeName: document.querySelector('#active-name'),
  activeLineage: document.querySelector('#active-lineage'),
  activePills: document.querySelector('#active-pills'),
  activeSprite: document.querySelector('#active-sprite'),
  bondValue: document.querySelector('#bond-value'),
  energyValue: document.querySelector('#energy-value'),
  satietyValue: document.querySelector('#satiety-value'),
  mischiefValue: document.querySelector('#mischief-value'),
  searchInput: document.querySelector('#search-input'),
  rarityFilter: document.querySelector('#rarity-filter'),
  attributeFilter: document.querySelector('#attribute-filter'),
  dexGrid: document.querySelector('#dex-grid'),
  dexCount: document.querySelector('#dex-count'),
  detailTitle: document.querySelector('#detail-title'),
  detailRarity: document.querySelector('#detail-rarity'),
  detailLore: document.querySelector('#detail-lore'),
  detailMeta: document.querySelector('#detail-meta'),
  detailSkills: document.querySelector('#detail-skills'),
  formsGrid: document.querySelector('#forms-grid'),
  hostTotals: document.querySelector('#host-totals'),
  milestones: document.querySelector('#milestones'),
  recentEvents: document.querySelector('#recent-events'),
  cardTemplate: document.querySelector('#dex-card-template'),
};

const formatNumber = (value) => new Intl.NumberFormat().format(value ?? 0);

function makePill(text) {
  const pill = document.createElement('span');
  pill.className = 'pill';
  pill.textContent = text;
  return pill;
}

function renderActive(payload) {
  const { active } = payload;
  el.totalLineages.textContent = payload.app.total_lineages;
  el.totalForms.textContent = payload.app.total_forms;
  el.activeName.textContent = `${active.nickname} // ${active.current_form_name}`;
  el.activeLineage.textContent = `${active.lineage.display_name} • ${active.rarity.toUpperCase()} • ${active.specialty}`;
  el.activePills.replaceChildren(
    makePill(`Mood: ${active.mood}`),
    makePill(`Personality: ${active.personality}`),
    makePill(`Intelligence: ${active.intelligence}`),
    makePill(`Tokens: ${formatNumber(active.lifetime_tokens)}`),
    ...active.active_skills.map((skill) => makePill(skill)),
  );
  el.activeSprite.textContent = active.lineage.forms[active.current_form - 1].sprite.join('\n');
  el.bondValue.textContent = `${active.bond}%`;
  el.energyValue.textContent = `${active.energy}%`;
  el.satietyValue.textContent = `${active.satiety}%`;
  el.mischiefValue.textContent = `${active.mischief}%`;
}

function renderDexGrid() {
  el.dexGrid.replaceChildren();
  el.dexCount.textContent = `${state.filtered.length} lineages visible`;
  state.filtered.forEach((lineage) => {
    const node = el.cardTemplate.content.firstElementChild.cloneNode(true);
    node.dataset.lineageId = lineage.lineage_id;
    if (lineage.is_active) node.classList.add('is-active');
    if (lineage.lineage_id === state.selectedLineageId) node.classList.add('is-selected');
    node.querySelector('.card-badge').textContent = lineage.rarity;
    node.querySelector('h4').textContent = lineage.display_name;
    node.querySelector('.card-attributes').textContent = lineage.attributes;
    node.querySelector('.card-specialty').textContent = lineage.specialty;
    node.querySelector('.card-forms').textContent = lineage.forms.map((form) => form.name).join(' → ');
    node.addEventListener('click', () => {
      state.selectedLineageId = lineage.lineage_id;
      renderDexGrid();
      renderDetail();
    });
    el.dexGrid.appendChild(node);
  });
}

function renderDetail() {
  const lineage = state.payload.dex.find((item) => item.lineage_id === state.selectedLineageId) ?? state.payload.active.lineage;
  el.detailTitle.textContent = lineage.display_name;
  el.detailRarity.textContent = lineage.is_active ? `${lineage.rarity} • ACTIVE LINEAGE` : lineage.rarity;
  el.detailLore.textContent = lineage.lore;
  el.detailMeta.replaceChildren(
    ...[
      `Attributes: ${lineage.attributes}`,
      `Specialty: ${lineage.specialty}`,
      `Intelligence band: ${lineage.intelligence_band.join('–')}`,
      `Personalities: ${lineage.personality_pool.join(', ')}`,
    ].map((text) => {
      const wrap = document.createElement('div');
      wrap.className = 'detail-meta-item';
      wrap.textContent = text;
      return wrap;
    }),
  );
  el.detailSkills.replaceChildren(...lineage.signature_skills.map((skill) => makePill(skill)));
  el.formsGrid.replaceChildren(
    ...lineage.forms.map((form) => {
      const article = document.createElement('article');
      article.className = 'form-card';
      if (lineage.is_active && lineage.active_form === form.form_index) article.classList.add('is-active');
      article.innerHTML = `
        <small>FORM ${form.form_index}</small>
        <h4>${form.name}</h4>
        <p>${form.title}</p>
        <p><strong>${formatNumber(form.milestone_tokens)}</strong> lifetime tokens</p>
        <p>${form.cosmetic_flair}</p>
        ${form.capstone_passive ? `<p>Capstone: ${form.capstone_passive}</p>` : ''}
        <pre>${form.sprite.join('\n')}</pre>
      `;
      return article;
    }),
  );
}

function renderPulse(payload) {
  el.hostTotals.replaceChildren(
    ...Object.entries(payload.pulse.host_totals).sort((a, b) => b[1] - a[1]).map(([host, total]) => {
      const li = document.createElement('li');
      li.innerHTML = `<strong>${host}</strong><br /><small>${formatNumber(total)} tokens</small>`;
      return li;
    }),
  );
  el.milestones.replaceChildren(
    ...payload.pulse.milestones.map((milestone) => {
      const li = document.createElement('li');
      li.innerHTML = `<strong>Form ${milestone.form}</strong><br /><small>${formatNumber(milestone.threshold_tokens)} tokens • ${milestone.unlocked ? 'Unlocked' : 'Locked'}</small>`;
      return li;
    }),
  );
  el.recentEvents.replaceChildren(
    ...payload.pulse.recent_events.slice().reverse().map((event) => {
      const li = document.createElement('li');
      li.innerHTML = `<strong>${event.host}</strong><br /><small>${event.timestamp || 'unknown'} • ${formatNumber(event.total_tokens)} tokens</small>`;
      return li;
    }),
  );
}

function applyFilters() {
  const search = el.searchInput.value.trim().toLowerCase();
  const rarity = el.rarityFilter.value;
  const attribute = el.attributeFilter.value;
  state.filtered = state.payload.dex.filter((lineage) => {
    const haystack = [
      lineage.display_name,
      lineage.specialty,
      lineage.attributes,
      lineage.lore,
      ...lineage.signature_skills,
    ].join(' ').toLowerCase();
    const rarityMatch = rarity === 'all' || lineage.rarity === rarity;
    const attributeMatch =
      attribute === 'all' || lineage.primary_attribute === attribute || lineage.secondary_attribute === attribute;
    const searchMatch = !search || haystack.includes(search);
    return rarityMatch && attributeMatch && searchMatch;
  });
  renderDexGrid();
}

async function boot() {
  const response = await fetch('/api/app-state');
  const payload = await response.json();
  state.payload = payload;
  state.selectedLineageId = payload.active.lineage.lineage_id;
  renderActive(payload);
  renderPulse(payload);
  applyFilters();
  renderDetail();
}

el.searchInput.addEventListener('input', applyFilters);
el.rarityFilter.addEventListener('change', applyFilters);
el.attributeFilter.addEventListener('change', applyFilters);

boot().catch((error) => {
  console.error(error);
  el.dexGrid.innerHTML = `<p>Failed to load Buddydex data: ${error}</p>`;
});
