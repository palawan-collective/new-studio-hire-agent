const icons={Home:'<path d="m3 10 9-7 9 7v10H3z"/><path d="M9 20v-7h6v7"/>',Tools:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',Projects:'<path d="M3 7h7l2 3h9v10H3z"/>',Agents:'<rect x="4" y="7" width="16" height="13" rx="3"/><path d="M12 3v4M8 12h.1M16 12h.1M8 16h8"/>',Automations:'<path d="M12 2v5m0 10v5M2 12h5m10 0h5"/><circle cx="12" cy="12" r="5"/>',Integrations:'<path d="M8 3v6m8-6v6M5 9h14v3a7 7 0 0 1-14 0zm7 10v3"/>','AI & Models':'<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4m6-4v4M9 18v4m6-4v4M2 9h4m-4 6h4m12-6h4m-4 6h4"/>',Storage:'<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14c0 4 18 4 18 0V5M3 12c0 4 18 4 18 0"/>',Team:'<circle cx="9" cy="7" r="4"/><path d="M2 21v-3a7 7 0 0 1 14 0v3M17 4a4 4 0 0 1 0 8m1 3a6 6 0 0 1 4 6"/>',Admin:'<circle cx="12" cy="12" r="3"/><path d="M12 2v4m0 12v4M2 12h4m12 0h4M5 5l3 3m8 8 3 3M5 19l3-3m8-8 3-3"/>',Creative:'<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8" cy="8" r="2"/><path d="m3 18 6-6 4 4 3-3 5 5"/>',Website:'<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M12 17v5m-5 0h10"/>',Research:'<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>',Documents:'<path d="M5 2h9l5 5v15H5zM14 2v6h5M8 12h8m-8 4h8"/>'};

const $ = selector => document.querySelector(selector);
const main = $('#main');
const modal = $('#modal');
const preview = Boolean(window.STUDIO_PREVIEW) || location.protocol === 'file:';
const guestPreferences = {};
function guestPreference(key, value) {
  try {
    if (value === undefined) return sessionStorage.getItem('studio-'+key);
    sessionStorage.setItem('studio-'+key,value);
  } catch {
    if (value === undefined) return guestPreferences[key];
    guestPreferences[key] = value;
  }
}
const escapeText = value => String(value ?? '').replace(/[&<>"']/g, character =>
  ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[character]);
const e = escapeText;
const ico = name => `<svg viewBox="0 0 24 24" aria-hidden="true">${Object.hasOwn(icons, name) ? icons[name] : icons.Tools}</svg>`;
const statuses = {'free':'Available', 'paid':'Paid · unavailable during launch', 'coming-soon':'Coming soon',
  'maintenance':'Maintenance', 'unpublished':'Unpublished', 'disabled':'Disabled'};
const currencies = ['PHP', 'USD', 'EUR'];
const settings = {state:null, user:null, page:'Home', admin:null, recovery:false, invite:'', returnTo:null, focus:null, saving:false};
const imageAccept = 'image/png,image/jpeg,image/webp,image/gif';
const fileAccept = imageAccept + ',video/mp4,video/webm,video/quicktime';
const navigation = ['Home','Tools','Projects','Agents','Automations','Integrations','AI & Models','Storage','Team','Help','Settings','Checkout','Orders','Admin'];

function mediaURL(value) {
  if (typeof value !== 'string') return '';
  return /^(?:assets\/[a-z][a-z0-9-]*\.webp|\/api\/media\/[0-9a-f]{32})$/.test(value) ? value : launchURL(value);
}

function launchURL(value) {
  if (typeof value !== 'string' || /[\s"'<>\\()]/.test(value)) return '';
  try {
    const url = new URL(value);
    return url.protocol === 'https:' && !url.username && !url.password ? value : '';
  } catch {
    return '';
  }
}

async function jsonResponse(response) {
  if (!/\bapplication\/(?:[a-z.+-]*\+)?json\b/i.test(response.headers.get('content-type') || '')) {
    throw new Error(`Studio API returned an unexpected response (${response.status}). Try reconnecting. `.trim());
  }
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error('Studio API returned incomplete data. Try reconnecting.');
  }
  if (!response.ok) throw Object.assign(new Error(data.error || 'The request failed.'), {status:response.status, code:data.code});
  return data;
}

async function api(path, method='GET', data) {
  if (preview) throw new Error('Connect to the Studio server to use this feature.');
  return jsonResponse(await fetch('/api/' + path, {method, credentials:'same-origin',
    ...(data === undefined ? {} : {headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)})}));
}

function showModal(title, content) {
  if (modal.classList.contains('hidden')) settings.focus = document.activeElement;
  modal.innerHTML = `<article><h2 id="dialogTitle">${e(title)}</h2>${content}<p class="error" role="alert" id="dialogError"></p><button data-action="close">Close</button></article>`;
  modal.classList.remove('hidden');
  syncWorkspaceInteraction();
  modal.querySelector('input,button,a[href]')?.focus();
}

function closeModal() {
  modal.classList.add('hidden');
  syncWorkspaceInteraction();
  settings.focus?.focus();
}

function syncWorkspaceInteraction() {
  const locked = settings.saving || !modal.classList.contains('hidden');
  main.inert = locked;
  $('#sidebar').inert = locked;
  $('.menu').inert = locked;
  main.setAttribute('aria-busy', String(settings.saving));
}

function toggleMenu(force) {
  const open = $('#sidebar').classList.toggle('open', force);
  $('.menu').setAttribute('aria-expanded', String(open));
}

$('.menu').onclick = () => toggleMenu(!$('#sidebar').classList.contains('open'));
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') {
    closeModal();
    toggleMenu(false);
  }
  if (event.key === 'Tab' && !modal.classList.contains('hidden')) {
    const items = [...modal.querySelectorAll('button:not(:disabled), input:not(:disabled), select, textarea, a[href]')];
    if (items.length && (event.shiftKey ? document.activeElement === items[0] : document.activeElement === items.at(-1))) {
      event.preventDefault();
      (event.shiftKey ? items.at(-1) : items[0]).focus();
    }
  }
});

function field(label, name, value='', type='text', extra='') {
  return `<label class="field">${e(label)}<input type="${type}" name="${name}" value="${e(value)}" ${extra}></label>`;
}

function textarea(label, name, value='') {
  return `<label class="field">${e(label)}<textarea name="${name}" rows="3">${e(value)}</textarea></label>`;
}

function select(label, name, values, current, empty='') {
  const options = Array.isArray(values) ? values.map(x => [x,x]) : Object.entries(values);
  return `<label class="field">${e(label)}<select name="${name}">${empty ? `<option value="">${e(empty)}</option>` : ''}${options.map(([key, title]) => `<option value="${e(key)}" ${key === current ? 'selected' : ''}>${e(title)}</option>`).join('')}</select></label>`;
}

function button(label, action, attrs='') {
  return `<button type="button" data-action="${action}" ${attrs}>${e(label)}</button>`;
}

const formError = '<p class="error form-error" role="alert"></p>';
function values(form) {return Object.fromEntries(new FormData(form));}
function bindForm(form, callback) {
  form.onsubmit = async event => {
    event.preventDefault();
    const submit = event.submitter || form.querySelector('[type=submit]');
    if (submit) submit.disabled = true;
    const error = form.querySelector('.form-error') || $('#dialogError');
    if (error) error.textContent = '';
    try { await callback(values(form), form); }
    catch (failure) { if (error) error.textContent = failure.message; }
    finally { if (submit) submit.disabled = false; }
  };
}

function signedIn() { return !!settings.user; }
function administrator() { return settings.user?.role === 'admin'; }
function live() { return !preview && !!settings.state; }
function state() { return settings.state; }
function statusLine(text) { $('#workspaceStatus').textContent = text; }
function renderError(error) {
  statusLine('Service unavailable');
  $('#nav').replaceChildren();
  main.innerHTML = `<div class="admin"><h1>MerQato Studio</h1><p class="error" role="alert">${e(error.message)}</p>${button('Reconnect','retry')}</div>`;
}

async function reloadSession() {
  const session = await api('auth');
  settings.user = session.user;
  settings.recovery = session.recovery;
}
async function reloadPublic() {
  settings.state = await api('state');
}
async function init() {
  if (preview) {
    settings.state = window.STUDIO_PREVIEW;
    if (!settings.state) {
      main.innerHTML = '<div class="admin"><h1>MerQato Studio</h1><p>Open preview.html for offline viewing or start the Studio server.</p></div>';
      statusLine('Studio setup');
      return;
    }
    statusLine('Standalone preview');
    render();
    return;
  }
  try {
    await Promise.all([reloadSession(), reloadPublic()]);
    statusLine('Studio workspace');
    const params = new URLSearchParams(location.hash.slice(1));
    if (params.has('invite')) settings.invite = params.get('invite');
    if (params.has('reset') || params.has('invite')) history.replaceState(null, '', location.pathname);
    render();
    if (params.has('reset')) authForm('reset', params.get('reset'));
    else if (settings.invite && signedIn()) openInvite();
    else if (settings.invite) authForm();
  } catch (error) { renderError(error); }
}

function navigate(next) {
  settings.page = next;
  settings.admin = null;
  closeModal();
  toggleMenu(false);
  render();
  window.scrollTo(0,0);
}

function render() {
  if (!state()) return;
  const site = state();
  const userTheme = settings.user?.preferences?.theme || guestPreference('theme') || site.theme;
  document.body.classList.toggle('light', userTheme === 'light');
  document.body.style.setProperty('--red', site.accent);
  document.body.style.setProperty('--studio-font', site.website?.font || 'Inter');
  $('.logo').src = mediaURL(site.logo) || 'assets/logo.webp';
  $('#workspaceName').textContent = site.website?.workspace || 'Palawan Workspace';
  document.title = site.website?.title || 'MerQato Studio';
  document.querySelector('meta[name=description]')?.setAttribute('content', site.website?.description || '');
  document.querySelector('link[rel=icon]')?.setAttribute('href', mediaURL(site.website?.favicon) || 'assets/logo.webp');
  const nav = [...site.nav.filter(n => n !== 'Admin'), ...(administrator() ? ['Admin'] : [])];
  const navItems = nav.map(n => `<button data-nav="${e(n)}" ${settings.page === n ? 'class="active" aria-current="page"' : ''}>${ico(n)}<span>${e(site.navLabels?.[n] || n)}</span></button>`);
  const freeTools = `<a href="https://tools.merqato.digital" target="_blank" rel="noopener" style="text-align:left;border:0;background:none;display:flex;align-items:center;gap:13px;padding:13px 16px;color:inherit;text-decoration:none;min-height:44px">${ico('Tools')}<span>Free tools</span></a>`;
  const toolsIndex = nav.indexOf('Tools');
  navItems.splice(toolsIndex >= 0 ? toolsIndex + 1 : Math.min(1, navItems.length), 0, freeTools);
  $('#nav').innerHTML = navItems.join('');
  if (settings.page === 'Admin') {
    if (administrator()) adminPage();
    else navigate('Home');
  } else if (['Home','Tools'].includes(settings.page)) home();
  else sectionPage(settings.page);
}

function currentCurrency() { return settings.user?.preferences?.currency || guestPreference('currency') || state().currency; }
function price(currency=currentCurrency()) {
  return new Intl.NumberFormat({PHP:'en-PH',USD:'en-US',EUR:'en-IE'}[currency], {style:'currency',currency}).format(0);
}

async function setPreferences(theme, currency) {
  if (signedIn()) settings.user.preferences = await api('preferences','PUT',{theme,currency});
  else {
    guestPreference('theme',theme);
    guestPreference('currency',currency);
  }
  render();
}

function allApps() {
  const apps = state().apps;
  if (apps.some(a=>a.id===10)) return apps;
  return [{id:10, name:'MerQato Everyday Tools', desc:'Convert files, edit PDFs, prepare documents and get everyday work done — privately, in your browser.', icon:'Tools', enabled:true, url:'https://tools.merqato.digital', category:'tools', status:'free'}, ...apps];
}

function home() {
  const site = state();
  const heroArt = mediaURL(site.hero) || 'assets/hero.webp';
  const catalogue = allApps();
  const toolPage = settings.page === 'Tools';
  const popularTools = [
    {title:'Convert a file', desc:'Pick a format and convert in your browser', url:'https://tools.merqato.digital/#tools'},
    {title:'Compress a PDF', desc:'Reduce PDF file size quickly', url:'https://tools.merqato.digital/compress-pdf/'},
    {title:'Scan a document', desc:'OCR and scan to text or PDF', url:'https://tools.merqato.digital/document-scanner/'},
    {title:'Remove a background', desc:'Make backgrounds transparent', url:'https://tools.merqato.digital/remove-background/'},
    {title:'Make an ID photo', desc:'Passport and ID photo sizes', url:'https://tools.merqato.digital/passport-photo-maker/'},
    {title:'Convert audio to text', desc:'Transcribe audio and video files', url:'https://tools.merqato.digital/audio-to-text/'}
  ];
  main.innerHTML = `<section class="hero" id="hero">
    <div class="top">${button(document.body.classList.contains('light') ? '☾' : '☀','theme','aria-label="Toggle theme"')}
    <select id="currency" aria-label="Currency">${currencies.map(c => `<option ${c===currentCurrency()?'selected':''}>${c}</option>`).join('')}</select>
    ${button(signedIn() ? 'Account' : 'Sign in',signedIn() ? 'settings' : 'auth')}</div>
    <div class="eyebrow">YOUR CREATIVE WORKSPACE</div><h1>${e(site.heading)}</h1><p>${e(site.subtitle)}</p>
    <form id="heroGuide" class="prompt"><span class="ico" aria-hidden="true">✦</span><input name="question" aria-label="Find a tool or tell us what you need" placeholder="Find a tool or tell us what you need..."><button class="red" aria-label="Get help">➤</button></form>
    <div class="suggestions">${['Edit a photo','Design a logo','Edit a PDF'].map((title,index)=>button(title,'quick',`data-id="${index}"`)).join('')}</div>
    </section><div class="content">${site.website?.announcement ? `<p class="notice">${e(site.website.announcement)}</p>`:''}
    <div class="sectionline"><h2>Popular tools</h2></div>
    <div class="grid">${popularTools.map(p=>`<article class="tile"><span class="ico">${ico('Tools')}</span><h3>${e(p.title)}</h3><p>${e(p.desc)}</p><a class="arrow" style="display:inline-grid;place-items:center;text-decoration:none" href="${e(p.url)}" target="_blank" rel="noopener" aria-label="Open ${e(p.title)}">→</a></article>`).join('')}</div>
    <div class="sectionline" style="margin-top:24px"><h2>${toolPage ? 'Tool catalogue' : 'Your applications'}</h2></div>
    <div class="launchbar"><div><strong>${e(site.plan.name)}</strong><small>${site.entitled ? 'Free access is active.' : 'Free account access during launch.'}</small></div>${button(site.entitled ? 'View access' : price() + ' · Get access','checkout','class="red"')}</div>
    ${toolPage && site.categories?.length ? select('Category','category',Object.fromEntries(site.categories.map(c=>[c.id,c.name])), '', 'All categories') : ''}
    <div class="grid" id="catalogue">${cards(catalogue.filter(a=>a.id===10 || a.id===4))}</div>
    <details class="panel" style="margin-top:16px"><summary style="cursor:pointer;font-weight:600">Coming soon</summary><div class="grid" style="margin-top:12px">${cards(catalogue.filter(a=>a.id!==10 && a.id!==4))}</div></details>
    ${site.sections.map(s=>`<section class="panel"><h3>${e(s.title)}</h3><p class="sub">${e(s.body)}</p></section>`).join('')}
    <footer>${e(site.website?.footer || '')} ${site.website?.contact ? `<a href="mailto:${e(site.website.contact)}">${e(site.website.contact)}</a>` : ''}</footer></div>`;
  $('#hero').style.backgroundImage = `linear-gradient(90deg,#071721 18%,#071721b5 48%,#07172110),linear-gradient(0deg,#071017 0%,transparent 68%),url("${heroArt}")`;
  $('#currency').onchange = event => setPreferences(document.body.classList.contains('light') ? 'light':'dark',event.target.value).catch(notice);
  $('#heroGuide').onsubmit = event => {event.preventDefault(); guide(values(event.currentTarget).question);};
  const filter = $('[name=category]');
  if (filter) filter.onchange = () => {$('#catalogue').innerHTML = cards(catalogue.filter(a=>!filter.value || a.category===filter.value));};
}

function cards(applications) {
  return applications.map(a=>`<article class="tile ${a.id===4?'studio-tile':''} ${!a.enabled?'future':''}">
    ${mediaURL(a.image) ? `<img class="card-art" src="${e(mediaURL(a.image))}" alt="">` : ''}
    <span class="ico">${ico(a.icon)}</span><h3>${e(a.name)}</h3><p>${e(a.desc)}</p>
    ${a.id===4 ? `<div class="studio-icons">${state().studioEditors.map(t=>mediaURL(t.image) ? `<img src="${e(mediaURL(t.image))}" alt="${e(t.name)}">` : '').join('')}</div>` : ''}
    <span class="status">${e(statuses[a.status] || statuses['coming-soon'])}</span>
    ${button('→','application',`class="arrow" data-id="${a.id}" aria-label="Open ${e(a.name)} details"`)}</article>`).join('') || '<p class="sub">No applications in this category.</p>';
}

function editorList(list, accessible=true) {
  return `<div class="studio-editors">${list.map(editor=>{
    const url = accessible && editor.status==='free' ? launchURL(editor.url) : '';
    const contents = `${mediaURL(editor.image) ? `<img src="${e(mediaURL(editor.image))}" alt="">` : ''}
      <span><strong>${e(editor.name)} · ${e(editor.kind)}</strong><small>${e(editor.desc)}</small>${editor.status!=='free' ? `<small>${e(statuses[editor.status])}</small>` : ''}</span>`;
    return url ? `<a class="studio-editor" href="${e(url)}" target="_blank" rel="noopener">${contents}<span class="go-icon">↗</span></a>` :
      `<div class="studio-editor">${contents}</div>`;
  }).join('')}</div>`;
}

function application(item, draft=false) {
  if (!item) return;
  const access = state().entitled && item.status==='free' && !draft;
  const children = item.id===4 ? (draft ? item.children : state().studioEditors) : item.children || [];
  showModal(item.name, `<p>${e(item.desc)}</p><p class="sub">${e(statuses[item.status] || 'Coming soon')}</p>
    ${mediaURL(item.logo || item.image) ? `<img class="editor-preview" src="${e(mediaURL(item.logo || item.image))}" alt="">` : ''}
    ${mediaURL(item.video) ? `<video controls preload="metadata" src="${e(mediaURL(item.video))}"></video>` : ''}
    ${(item.screenshots || []).filter(mediaURL).map(url=>`<img class="editor-preview" src="${e(mediaURL(url))}" alt="Application screenshot">`).join('')}
    <p>${e(item.instructions || '')}</p>${editorList(children, access)}
    ${access && launchURL(item.url) ? `<a class="link-button" href="${e(item.url)}" target="_blank" rel="noopener">Open application ↗</a>` : ''}
    ${!draft && !access && item.status==='free' ? button('Get free access','checkout','class="red"') : ''}`);
}

function quickEditor(index) {
  const editor = state().studioEditors.find(t=>t.slug===['binturong','tandikan','pawikan'][index]);
  if (!editor) return guide(['photo','logo','PDF'][index]);
  const access = state().entitled && state().apps.find(a=>a.id===4)?.status==='free';
  showModal(editor.name, editorList([editor], access) +
    (!access && editor.status==='free' ? button('Get free access','checkout','class="red"') : '') +
    button('Open Studio Guide','guide',`data-question="${e(editor.kind)}"`));
}

function checkout() {
  showModal(state().plan.name, `<p class="price">${price()}</p>
  <p>${state().entitled ? 'Your free launch access is active.' : 'Activate free access for this account. No payment is required.'}</p>
  ${preview ? '<p>Open the connected Studio to activate free access.</p>' : (!state().entitled ? button('Activate free access','activate','class="red"') : '')}
  ${state().entitled ? button('Browse tools','browse') : ''}`);
}

async function activate() {
  if (!signedIn()) {
    settings.returnTo = 'checkout';
    authForm();
    return;
  }
  const order = await api('checkout','POST',{currency:currentCurrency()});
  await reloadPublic();
  showModal('Free access activated',`<p>${e(order.currency)} 0 · Access is recorded for this account.</p>${button('Browse tools','browse','class="red"')} ${button('Get help','guide','data-question="free access"')}`);
}

function authForm(action='login', token='') {
  if (preview) return showModal('Sign in', '<p>Open the connected workspace to use an account.</p>');
  const names = {login:'Sign in',register:'Create an account',forgot:'Recover your password',reset:'Set a new password'};
  showModal(names[action], `<form id="authForm">
    ${action!=='reset' ? field('Email','email','','email','required autocomplete="email"') : ''}
    ${action!=='forgot' ? field('Password','password','','password',`required minlength="${action==='login'?1:12}" maxlength="128" autocomplete="${action==='login'?'current-password':'new-password'}"`) : ''}
    <button class="red" type="submit">${e(names[action])}</button>${formError}
  </form><div class="app-actions">
    ${action!=='login' ? button('Sign in','auth') : button('Create an account','register')}
    ${action==='login' && settings.recovery ? button('Forgot password','forgot') : ''}
  </div>`);
  bindForm($('#authForm'), async data => {
    await api('auth','POST',{...data, action, ...(token ? {token} : {})});
    if (action==='forgot') return showModal('Check your email','<p>If the address has an account, a recovery link will be sent.</p>');
    if (action==='reset') return authForm();
    await Promise.all([reloadSession(),reloadPublic()]);
    const next = settings.returnTo;
    settings.returnTo = null;
    render();
    closeModal();
    if (settings.invite) openInvite();
    else if (next==='checkout') checkout();
    else if (next && navigation.includes(next)) navigate(next);
  });
}

function notice(error) { showModal('Studio message',`<p>${e(error.message || error)}</p>`); }

async function guide(question='') {
  const custom = live() ? await api('guide').catch(()=>[]) : [];
  const topics = [...custom,...state().guide];
  const words = String(question).toLowerCase().match(/[a-z0-9]{3,}/g)?.filter(w=>!['how','the','can','what','with','you'].includes(w)) || [];
  const result = topics.map(topic=>({topic,score:words.filter(w=>(topic.name+' '+(topic.keys||'')).toLowerCase().includes(w)).length}))
    .sort((a,b)=>b.score-a.score)[0];
  showModal('Studio Guide', `<p>${e(result?.score ? result.topic.description : 'Choose a topic below for step-by-step help.')}</p>
    ${topics.map(t=>`<p>${button(t.name,'guide',`data-question="${e(t.name)}"`)}</p>`).join('')}`);
}

const sectionInfo = {
  Projects:['projects','Create and organize your workspace projects.'],
  Agents:['agents','Browse the Studio Guide and the agent catalogue.'],
  Automations:['automations','Save workflow drafts. Automated runs are unavailable during launch.'],
  Integrations:['integrations','View application connection settings and their availability.'],
  'AI & Models':['models','Provider activation is unavailable during launch.'],
  Storage:['storage','Upload, preview, download and organize your workspace files.'],
  Team:['teams','Manage team membership and share invitations.'],
  Orders:['orders','Your launch activations and order history.'],
};

function shell(title, description='', inner='') {
  return `<div class="admin">${button('← Workspace','home')}<h1>${e(title)}</h1>
    ${description ? `<p class="sub">${e(description)}</p>` : ''}${inner}</div>`;
}

function sectionPage(page) {
  if (page==='Help') {
    main.innerHTML = shell('Studio Guide','Help with editing, free access and your workspace.',
      `<form class="panel" id="helpForm">${field('What do you need help with?','question')}<button type="submit" class="red">Get help</button></form>
        <div class="panel">${state().guide.map(topic=>`<p>${button(topic.name,'guide',`data-question="${e(topic.name)}"`)}</p>`).join('')}</div>`);
    $('#helpForm').onsubmit = event=>{event.preventDefault();guide(values(event.currentTarget).question);};
    return;
  }
  if (page==='Settings') return settingsPage();
  if (page==='Checkout') {
    main.innerHTML = shell('Checkout','Free launch access',`<div class="panel"><p class="price">${price()}</p>
      <p>${state().entitled ? 'Your account already has free access.' : 'Activate the free launch plan for your account.'}</p>
      ${button(state().entitled ? 'Browse tools' : 'Get access',state().entitled ? 'browse':'checkout','class="red"')}</div>`);
    return;
  }
  const info = sectionInfo[page];
  if (!info) {
    main.innerHTML = shell(state().navLabels?.[page] || page, '',
      state().sections.map(sec=>`<section class="panel"><h2>${e(sec.title)}</h2><p>${e(sec.body)}</p></section>`).join(''));
    return;
  }
  const [kind, description] = info;
  if (!signedIn() && kind!=='agents') {
    main.innerHTML = shell(page,description,`<div class="panel"><p>${preview ? 'Open the connected workspace to use this feature.' : 'Sign in to use this feature.'}</p>
      ${preview ? '' : button('Sign in','auth-page','class="red"')}</div>`);
    return;
  }
  main.innerHTML = shell(page,description,`<div class="panel" id="records">${kind==='agents' ? button('Open Studio Guide','help') : 'Loading…'}</div>`);
  if (live()) drawRecords(kind, page);
}

function settingsPage() {
  main.innerHTML = shell('Settings','Theme and currency preferences',`<form id="preferences" class="panel">
    <div class="formgrid">${select('Theme','theme',['dark','light'],document.body.classList.contains('light')?'light':'dark')}
    ${select('Currency','currency',currencies,currentCurrency())}</div><button type="submit" class="red">Save preferences</button>${formError}</form>
    <div class="panel"><h2>Account</h2>${signedIn() ? `<p>${e(settings.user.email)}</p>${button('Sign out','logout')}` : button('Sign in','auth-page')}</div>`);
  bindForm($('#preferences'), async prefs => {
    await setPreferences(prefs.theme,prefs.currency);
    statusLine('Preferences saved');
  });
}

async function drawRecords(kind, page, offset=0) {
  try {
    const data = await api(kind + '?limit=25&offset=' + offset);
    const target = $('#records');
    if (!target || settings.page!==page) return;
    const allowNew = ['projects','automations','teams'].includes(kind) || administrator() && ['agents','integrations','models','guide','skills'].includes(kind);
    target.innerHTML = `<div class="sectionline"><h2>${kind==='storage'?'Files':'Records'}</h2>
      ${allowNew ? button('Add record','record-new',`class="red" data-kind="${kind}"`) : ''}
      ${kind==='agents' ? button('Open Studio Guide','help') : ''}
      ${kind==='storage' ? uploadInput('Choose files', 'storage', true, fileAccept+',application/pdf') : ''}</div>
      ${data.length ? data.map(row=>recordRow(kind,row)).join('') : '<p class="sub">Nothing here yet.</p>'}
      ${pager(kind,offset,data.length)}`;
    target.querySelectorAll('[data-action=record-edit]').forEach((el)=>{el.onclick=()=>recordForm(kind,data.find(x=>x.id===el.dataset.id));});
    target.querySelectorAll('[data-action=file-preview]').forEach((el)=>{el.onclick=()=>filePreview(data.find(x=>x.id===el.dataset.id));});
    bindUploads(target);
  } catch (error) {
    if (settings.page===page && $('#records')) $('#records').textContent=error.message;
  }
}

function pager(kind, offset, length) {
  return `<div class="actions compact">
    ${offset ? button('Previous page','record-page',`data-kind="${kind}" data-offset="${offset-25}"`) : ''}
    ${length===25 ? button('Next page','record-page',`data-kind="${kind}" data-offset="${offset+25}"`) : ''}</div>`;
}

function recordRow(kind, row) {
  const attr = `data-kind="${e(kind)}" data-id="${e(row.id)}"`;
  const editable = ['projects','automations','guide','skills'].includes(kind) ||
    ['agents','integrations','models'].includes(kind) && administrator() ||
    kind==='teams' && ['owner','manager'].includes(row.role);
  const removable = editable && (kind!=='teams' || row.role==='owner') || kind==='storage';
  return `<div class="item"><div><strong>${e(row.name)}</strong><p class="sub">${e(row.description || row.status || '')}
    ${row.folder ? ' · '+e(row.folder) : ''}${row.role ? ' · '+e(row.role) : ''}${row.size ? ' · '+Math.ceil(row.size/1024)+' KB' : ''}
    ${kind==='orders' ? ' · '+e(row.currency)+' '+e(row.amount) : ''}</p></div>
    <div class="actions">${editable ? button('Edit','record-edit',attr) : ''}
    ${kind==='teams' ? button('Members','team-members',`${attr} data-title="${e(row.name)}" data-role="${e(row.role)}"`) : ''}
    ${kind==='storage' ? `${button('Preview','file-preview',attr)}<a class="link-button" href="${e(mediaURL(row.url))}?download=1">Download</a>${button('Rename','rename',`${attr} data-title="${e(row.name)}"`)}` : ''}
    ${removable ? button('Delete','record-delete',attr) : ''}</div></div>`;
}

function recordForm(kind, row={}) {
  showModal(row.id ? 'Edit record' : 'Add record',`<form id="recordForm">
    ${field('Name','name',row.name,'text','required maxlength="160"')}
    ${textarea(kind==='guide'?'Answer':'Description','description',row.description)}
    ${kind==='projects' ? field('Folder','folder',row.folder) : ''}
    ${kind==='guide' ? field('Search keywords','keys',row.keys) : ''}
    ${['agents','integrations','models'].includes(kind) ? field('HTTPS endpoint','url',row.url) : ''}
    <button class="red" type="submit">Save record</button>${formError}</form>`);
  bindForm($('#recordForm'),async data=>{
    await api(kind+(row.id ? '/'+row.id:''),row.id?'PUT':'POST',data);
    closeModal();
    if (settings.page==='Admin') adminRecords(kind);
    else drawRecords(kind,settings.page);
  });
}

function uploadInput(label, kind, multiple=false, accept=fileAccept, destination='') {
  return `<label class="field">${e(label)}<input type="file" data-upload="${kind}" data-destination="${destination}"
    accept="${accept}" ${multiple?'multiple':''}></label><p class="sub upload-status" role="status"></p>`;
}

function uploadFile(file, kind, progress, optimize=false) {
  return new Promise((resolve,reject)=>{
    if (file.size > state().maxUpload) return reject(new Error(`${file.name} exceeds the ${Math.round(state().maxUpload/100000)/10} MB upload limit.`));
    const request = new XMLHttpRequest();
    request.open('POST', '/api/uploads?scope='+(kind==='storage'?'workspace':'library')+(optimize?'&optimize=1':''));
    request.setRequestHeader('Content-Type',file.type || 'application/octet-stream');
    request.setRequestHeader('X-Filename',encodeURIComponent(file.name));
    request.upload.onprogress = event=>{if(event.lengthComputable) progress(Math.round(event.loaded/event.total*100));};
    request.onerror = ()=>reject(new Error('The upload connection was interrupted.'));
    request.onload = ()=>jsonResponse(new Response(request.responseText,{status:request.status,headers:{'Content-Type':request.getResponseHeader('Content-Type') || ''}})).then(resolve,reject);
    request.send(file);
  });
}

function bindUploads(root) {
  root.querySelectorAll('[data-upload]').forEach(input=>{
    input.onchange = async ()=>{
      const control = input.closest('label').nextElementSibling;
      const files = [...input.files];
      input.disabled = true;
      const failures = [];
      for (const file of files) {
        try {
          control.textContent = 'Uploading '+file.name+'…';
          const record = await uploadFile(file,input.dataset.upload,percent=>{control.textContent=file.name+' · '+percent+'%';},
            !!root.querySelector('[name=optimize]:checked'));
          if (input.dataset.destination) {
            const dest = root.querySelector('[name="'+input.dataset.destination+'"]');
            dest.value = dest.tagName==='TEXTAREA' && dest.value ? dest.value+'\n'+record.url : record.url;
          }
        } catch (error) { failures.push(error.message); }
      }
      input.disabled = false;
      input.value = '';
      if (!failures.length && !input.dataset.destination) {
        if (input.dataset.upload==='storage') drawRecords('storage','Storage');
        else loadLibrary();
      } else control.textContent = failures.join(' ') || 'Upload ready. Save this form to use it.';
    };
  });
}

function filePreview(file) {
  const url = mediaURL(file?.url);
  if (!url) return;
  const image = file.type.startsWith('image/');
  const video = file.type.startsWith('video/');
  showModal(file.name, `${image ? `<img class="editor-preview" src="${e(url)}" alt="${e(file.name)}">` :
    video ? `<video width="100%" src="${e(url)}" controls></video>` : '<p>Download this file to view it in your preferred reader.</p>'}
    <p><a class="link-button" href="${e(url)}?download=1">Download</a></p>`);
}

function renameFile(kind,id,title) {
  showModal('Rename file',`<form id="renameForm">${field('File name','name',title,'text','required maxlength="200"')}
    <button class="red" type="submit">Save name</button>${formError}</form>`);
  bindForm($('#renameForm'),async data=>{
    await api(kind+'/'+id,'PUT',data);closeModal();
    if (kind==='storage') drawRecords(kind,'Storage'); else loadLibrary();
  });
}

async function teamMembers(id,title,role) {
  const data = await api('teams/'+id);
  const manage = role==='manager' || role==='owner';
  showModal(title,`<div>${data.members.map(member=>`<div class="item"><span>${e(member.email)} · ${e(member.id===data.owner?'owner':member.role)}</span>
    ${manage && member.id!==data.owner ? `<div class="actions">${button(member.role==='manager'?'Make member':'Make manager','member-role',
      `data-team="${id}" data-id="${member.id}" data-role="${member.role==='manager'?'member':'manager'}" data-title="${e(title)}" data-self="${role}"`)}
      ${button('Remove','member-remove',`data-team="${id}" data-id="${member.id}" data-title="${e(title)}" data-self="${role}"`)}</div>` : ''}</div>`).join('')}</div>
    ${manage ? `<form id="inviteForm">${field('Invitee email','email','','email','required')}${select('Role','role',['member','manager'],'member')}
      <button type="submit" class="red">Create invitation link</button>${formError}<div id="inviteResult"></div></form>` : ''}`);
  if (manage) bindForm($('#inviteForm'),async data=>{
    const response = await api('teams/'+id+'/invitations','POST',data);
    $('#inviteResult').innerHTML=field('Share this sign-in link with the invitee','invitation',response.link,'text','readonly');
    $('#inviteResult input').select();
  });
}

function openInvite() {
  showModal('Team invitation',`<p>Accept this invitation as ${e(settings.user.email)}.</p>${button('Accept invitation','accept-invite','class="red"')}`);
}

let adminTab = 'Applications';
let draft = null;
const tabs = ['Applications','Website','Checkout','Media','Guide','Skills','Agents','Integrations','Models','Users','Orders','Audit'];

async function adminPage() {
  main.innerHTML = shell('Admin backoffice','Manage the application catalogue and workspace.',`<div class="actions panel">
    ${tabs.map(tab=>button(tab,'admin-tab',`data-tab="${tab}" aria-pressed="${tab===adminTab}"`)).join('')}</div>
    <div id="adminContent" class="panel">Loading…</div>`);
  try {
    if (!settings.admin) settings.admin = await api('admin/state');
    if (settings.page==='Admin') await drawAdmin();
  } catch(error) { if ($('#adminContent')) $('#adminContent').textContent=error.message; }
}

async function drawAdmin() {
  if (adminTab==='Applications') return drawApplications();
  if (adminTab==='Website') return websiteForm();
  if (adminTab==='Checkout') return planForm();
  if (adminTab==='Media') return loadLibrary();
  if (adminTab==='Users') return loadUsers();
  if (adminTab==='Orders') return loadAdminOrders();
  if (adminTab==='Audit') return loadAudit();
  return adminRecords(adminTab.toLowerCase());
}

async function saveConfiguration(payload) {
  settings.saving = true;
  syncWorkspaceInteraction();
  try {
    settings.admin = await api('admin/state','PUT',{revision:settings.admin.revision,payload});
    await reloadPublic();
    statusLine('Platform changes saved');
  } finally {
    settings.saving = false;
    syncWorkspaceInteraction();
  }
}

function drawApplications() {
  const {apps,categories} = settings.admin.payload;
  $('#adminContent').innerHTML = `<div class="sectionline"><h2>Application registry</h2>${button('Add application','app-new','class="red"')}</div>
    <div id="appForm"></div>
    ${apps.map((app,index)=>`<div class="item"><div><strong>${e(app.name)}</strong><p class="sub">${e(statuses[app.status] || statuses['coming-soon'])}</p></div>
    <div class="actions">${button('Edit','app-edit',`data-id="${app.id}"`)}
    ${button('Duplicate','app-duplicate',`data-id="${app.id}"`)}
    ${button('↑','app-move',`data-index="${index}" data-direction="-1" aria-label="Move ${e(app.name)} up" ${index===0?'disabled':''}`)}
    ${button('↓','app-move',`data-index="${index}" data-direction="1" aria-label="Move ${e(app.name)} down" ${index===apps.length-1?'disabled':''}`)}
    ${button('Delete','app-delete',`data-id="${app.id}"`)}</div></div>`).join('')}
    <h2>Categories</h2>${categories.map(cat=>`<div class="item"><strong>${e(cat.name)}</strong>
      ${button('Delete','category-delete',`data-id="${e(cat.id)}"`)}</div>`).join('')}
    <form id="categoryForm">${field('New category','name','','text','required maxlength="100"')}
      <button type="submit">Add category</button>${formError}</form>`;
  bindForm($('#categoryForm'),async data=>{
    const key=data.name.toLowerCase().trim().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
    const next=structuredClone(settings.admin.payload);
    next.categories.push({id:key,name:data.name});
    await saveConfiguration(next);
    drawApplications();
  });
}

function move(list, index, direction) {
  const other = index + direction;
  if (other>=0 && other<list.length) [list[index],list[other]]=[list[other],list[index]];
}

function appForm(item) {
  draft = structuredClone(item || {id:Date.now(),name:'',desc:'',url:'',status:'unpublished',icon:'Tools',children:[]});
  if (draft.id===4) draft.children=structuredClone(settings.admin.payload.studioEditors);
  drawAppForm();
  $('#appForm').scrollIntoView({block:'start'});
}

function drawAppForm() {
  const app=draft;
  $('#appForm').innerHTML=`<form id="editApplication" class="panel"><h3>${app.name ? 'Edit application' : 'Add application'}</h3>
    <div class="formgrid">
      ${field('Name','name',app.name,'text','required maxlength="120"')}
      ${field('Launch URL','url',app.url,'url')}
      ${select('Publication','status',statuses,app.status || 'coming-soon')}
      ${select('Category','category',Object.fromEntries(settings.admin.payload.categories.map(c=>[c.id,c.name])),app.category,'No category')}
      ${textarea('Description','desc',app.desc)}
      ${textarea('Tutorial or instructions','instructions',app.instructions)}
      <div>${field('Thumbnail','image',app.image)}${uploadInput('Upload thumbnail','media',false,imageAccept,'image')}</div>
      <div>${field('Application logo','logo',app.logo)}${uploadInput('Upload logo','media',false,imageAccept,'logo')}</div>
      <div>${textarea('Screenshots (one URL per line)','screenshots',(app.screenshots||[]).join('\n'))}${uploadInput('Upload screenshots','media',true,imageAccept,'screenshots')}</div>
      <div>${field('Demo video','video',app.video)}${uploadInput('Upload video','media',false,'video/mp4,video/webm,video/quicktime','video')}</div>
      ${currencies.map(c=>field('Future '+c+' price',c,app.pricing?.[c]||0,'number','min="0" step="0.01"')).join('')}
    </div><h3>Child tools</h3>
    ${(app.children||[]).map((child,index)=>`<div class="panel">
      <div class="formgrid">${field('Tool name','childName'+index,child.name,'text','required')}
      ${field('Type','childKind'+index,child.kind)}
      ${field('Description','childDesc'+index,child.desc)}
      ${field('Launch URL','childURL'+index,child.url,'url')}
      ${select('Publication','childStatus'+index,statuses,child.status)}
      <div>${field('Icon URL','childImage'+index,child.image)}${uploadInput('Upload editor icon','media',false,imageAccept,'childImage'+index)}</div></div>
      ${button('Remove child tool','child-remove',`data-index="${index}"`)}</div>`).join('')}
    <div class="actions">${button('Add child tool','child-add')}
    ${button('Preview','app-preview')}<button type="submit" class="red">Save application</button>${button('Cancel','app-cancel')}</div>${formError}</form>`;
  const form=$('#editApplication');
  bindUploads(form);
  bindForm(form,async formData=>{
    const next=structuredClone(settings.admin.payload);
    const updated=applicationDraft(formData);
    if(updated.id===4){next.studioEditors=updated.children;updated.children=[];}
    const index=next.apps.findIndex(a=>a.id===updated.id);
    if(index<0) next.apps.push(updated); else next.apps[index]=updated;
    await saveConfiguration(next);
    draft=null;
    drawApplications();
  });
}

function applicationDraft(data=values($('#editApplication'))) {
  return {...draft,name:data.name,desc:data.desc,url:data.url,status:data.status,category:data.category,
    image:data.image,logo:data.logo,video:data.video,instructions:data.instructions,
    pricing:Object.fromEntries(currencies.map(c=>[c,Number(data[c] || 0)])),
    screenshots:data.screenshots.split('\n').map(s=>s.trim()).filter(Boolean),
    children:draft.children.map((child,index)=>({...child,name:data['childName'+index],kind:data['childKind'+index],
      desc:data['childDesc'+index],url:data['childURL'+index],status:data['childStatus'+index],image:data['childImage'+index]}))};
}

function websiteForm() {
  const payload=settings.admin.payload;
  const site=payload.website;
  $('#adminContent').innerHTML=`<h2>Website and branding</h2><form id="websiteForm">
    <div class="formgrid">${field('Workspace name','workspace',site.workspace)}
    ${field('Homepage headline','heading',payload.heading,'text','required')}
    ${textarea('Homepage subtitle','subtitle',payload.subtitle)}
    ${field('Accent color','accent',payload.accent,'color')}
    ${select('Font','font',['Inter','Georgia','system-ui','Verdana'],site.font)}
    ${select('Default currency','currency',currencies,payload.currency)}
    ${select('Default theme','theme',['dark','light'],payload.theme)}
    <div>${field('Hero image','hero',payload.hero)}${uploadInput('Upload hero image','media',false,imageAccept,'hero')}</div>
    <div>${field('Header logo','logo',payload.logo)}${uploadInput('Upload header logo','media',false,imageAccept,'logo')}</div>
    <div>${field('Favicon','favicon',site.favicon)}${uploadInput('Upload favicon','media',false,imageAccept,'favicon')}</div>
    ${field('Page title','title',site.title)}${textarea('Search description','description',site.description)}
    ${field('Contact email','contact',site.contact,'email')}
    ${textarea('Footer','footer',site.footer)}${textarea('Announcement','announcement',site.announcement)}</div>
    <h3>Sidebar navigation</h3><p class="sub">Enter one route or custom section per line. Core routes are always available.</p>
    ${textarea('Navigation order','nav',payload.nav.join('\n'))}
    <div class="formgrid">${payload.nav.map((n,index)=>field(n+' label','navLabel'+index,payload.navLabels?.[n]||n)).join('')}</div>
    <h3>Homepage sections</h3><div id="websiteSections">
    ${payload.sections.map(section=>websiteSection(section)).join('')}</div>
    ${button('Add section','section-add')} <button type="submit" class="red">Save website</button>${formError}</form>`;
  const form=$('#websiteForm');
  bindUploads(form);
  bindForm(form,async data=>{
    const next=structuredClone(payload);
    for(const key of ['heading','subtitle','accent','currency','theme','logo','hero']) next[key]=data[key];
    for(const key of Object.keys(site)) next.website[key]=data[key];
    next.nav=data.nav.split('\n').map(s=>s.trim()).filter(Boolean);
    next.navLabels=Object.fromEntries(payload.nav.map((n,index)=>[n,data['navLabel'+index]||n]));
    next.sections=[...form.querySelectorAll('.website-section')].map(row=>({title:row.querySelector('[name=sectionTitle]').value,
      body:row.querySelector('[name=sectionBody]').value}));
    await saveConfiguration(next);
    render();
  });
}

function websiteSection(section={title:'',body:''}) {
  return `<div class="panel website-section">${field('Section title','sectionTitle',section.title,'text','required')}
    ${textarea('Section content','sectionBody',section.body)}
    <div class="actions">${button('Move up','section-up')}${button('Move down','section-down')}${button('Remove','section-remove')}</div></div>`;
}

function planForm() {
  const plan=settings.admin.payload.plan;
  $('#adminContent').innerHTML=`<h2>Launch plan and GCash</h2>
    <p class="sub">Paid checkout is disabled. The prices, QR and instructions are saved for a future release.</p>
    <form id="planForm"><div class="formgrid">${field('Plan name','name',plan.name,'text','required')}
    ${currencies.map(c=>field('Future '+c+' price',c,plan[c],'number','min="0" step="0.01"')).join('')}
    ${textarea('Payment instructions','instructions',plan.instructions)}
    <div>${field('GCash QR image','gcashQR',plan.gcashQR)}${uploadInput('Upload GCash QR','media',false,imageAccept,'gcashQR')}
    ${mediaURL(plan.gcashQR) ? `<img class="paymentqr" src="${e(mediaURL(plan.gcashQR))}" alt="Configured GCash code">` : ''}</div></div>
    <button type="submit" class="red">Save plan</button>${formError}</form><h3>Payment review</h3><div id="payments">Loading…</div>`;
  const form=$('#planForm');
  bindUploads(form);
  bindForm(form,async data=>{
    const next=structuredClone(settings.admin.payload);
    next.plan={...data,free:true,...Object.fromEntries(currencies.map(c=>[c,Number(data[c]||0)]))};
    await saveConfiguration(next);
    planForm();
  });
  loadPayments();
}

async function loadLibrary(offset=0) {
  const target=$('#adminContent');
  if (!target) return;
  try {
    const data=await api('media?limit=25&offset='+offset);
    if (adminTab!=='Media'|| !target.isConnected) return;
    target.innerHTML=`<div class="sectionline"><h2>Media library</h2></div>
      ${uploadInput('Upload images or videos','media',true)}<label><input type="checkbox" name="optimize"> Optimize uploaded images when smaller</label>
      <p class="sub">Up to ${Math.round(state().maxUpload/100000)/10} MB per file. Unpublished uploads stay in the library.</p>
      ${data.length ? data.map(file=>`<div class="item"><div><strong>${e(file.name)}</strong><p class="sub">${e(file.type)}</p></div>
        <div class="actions">${button('Preview','file-preview',`data-id="${file.id}"`)}${button('Copy URL','copy-media',`data-url="${e(file.url)}"`)}
        ${button('Replace','replace-media',`data-id="${file.id}" data-title="${e(file.name)}"`)}
        ${button('Rename','rename',`data-kind="media" data-id="${file.id}" data-title="${e(file.name)}"`)}
        ${button('Delete','record-delete',`data-kind="media" data-id="${file.id}"`)}</div></div>`).join('') : '<p>No media uploaded.</p>'}
      ${pager('media',offset,data.length)}`;
    target.querySelectorAll('[data-action=file-preview]').forEach(el=>{el.onclick=()=>filePreview(data.find(file=>file.id===el.dataset.id));});
    bindUploads(target);
  } catch(error){if(target.isConnected) target.textContent=error.message;}
}

async function adminRecords(kind,offset=0) {
  const target=$('#adminContent');
  if(!target) return;
  try {
    const data=await api(kind+'?limit=25&offset='+offset);
    if(!target.isConnected || adminTab.toLowerCase()!==kind) return;
    target.innerHTML=`<div class="sectionline"><h2>${e(adminTab)}</h2>${button('Add record','record-new',`data-kind="${kind}" class="red"`)}</div>
      ${data.length ? data.map(row=>recordRow(kind,row)).join('') : '<p>No records yet.</p>'}${pager(kind,offset,data.length)}`;
    target.querySelectorAll('[data-action=record-edit]').forEach(el=>{el.onclick=()=>recordForm(kind,data.find(row=>row.id===el.dataset.id));});
  } catch(error){if(target.isConnected) target.textContent=error.message;}
}

async function loadUsers(offset=0) {
  const target=$('#adminContent');
  const data=await api('users?limit=25&offset='+offset);
  if(adminTab!=='Users' || !target?.isConnected) return;
  target.innerHTML=`<h2>User accounts</h2>${data.map(user=>`<div class="item"><div><strong>${e(user.email)}</strong><p class="sub">${e(user.role)} · ${user.disabled?'Disabled':'Active'}</p></div>
    ${user.id===settings.user.id ? '' : button('Manage','manage-user',`data-id="${user.id}" data-title="${e(user.email)}" data-role="${e(user.role)}" data-disabled="${user.disabled}"`)}</div>`).join('')}
    ${pager('users',offset,data.length)}`;
}
async function loadAudit(offset=0) {
  const target=$('#adminContent');
  const data=await api('audit?limit=25&offset='+offset);
  if(adminTab!=='Audit' || !target?.isConnected) return;
  target.innerHTML=`<h2>Administrative activity</h2>${data.map(row=>`<div class="item"><div><strong>${e(row.action)}</strong>
    <p class="sub">${e(row.target)} · ${e(row.created_at)}</p></div></div>`).join('') || '<p>No administrative activity yet.</p>'}
    ${pager('audit',offset,data.length)}`;
}

async function loadAdminOrders(offset=0) {
  const target=$('#adminContent');
  const data=await api('admin/orders?limit=25&offset='+offset);
  if(adminTab!=='Orders' || !target?.isConnected) return;
  target.innerHTML=`<h2>Orders</h2>${data.map(row=>`<div class="item"><div><strong>${e(row.email)}</strong>
    <p class="sub">${e(row.currency)} ${e(row.amount)} · ${e(row.status)} · ${e(row.created_at)}</p></div></div>`).join('') || '<p>No orders yet.</p>'}
    ${pager('admin-orders',offset,data.length)}`;
}

async function loadPayments(offset=0) {
  const target=$('#payments');
  try {
    const data=await api('admin/payments?limit=25&offset='+offset);
    if(!target?.isConnected) return;
    target.innerHTML=`${data.map(row=>`<div class="item"><div><strong>${e(row.reference)}</strong>
      <p>${e(row.email)} · PHP ${e(row.amount)} · ${e(row.status)}</p></div><div class="actions">
      ${row.proof_id ? `<a class="link-button" href="/api/admin/payments/${e(row.id)}/proof">Download proof</a>` : ''}
      ${row.status==='pending' ? ['approved','rejected'].map(status=>button(status==='approved'?'Approve':'Reject',
        'payment-review',`data-id="${e(row.id)}" data-status="${status}"`)).join('') : ''}</div></div>`).join('') ||
      '<p class="sub">No payment submissions during free launch.</p>'}${pager('admin-payments',offset,data.length)}`;
  } catch(error) {if(target?.isConnected)target.textContent=error.message;}
}

function confirmChange(title, callback) {
  showModal(title,'<p>This change takes effect when confirmed.</p><form id="confirmation"><button type="submit" class="red">Confirm</button></form>');
  bindForm($('#confirmation'),async()=>{
    await callback();
    closeModal();
  });
}

async function removeRecord(kind,id) {
  await api(kind+'/'+id,'DELETE');
  if (settings.page!=='Admin') drawRecords(kind,settings.page);
  else if (kind==='media') loadLibrary();
  else adminRecords(kind);
}

function manageUser(data) {
  showModal(data.title,`<form id="manageUser">
    ${select('Platform role','role',['customer','admin'],data.role)}
    ${select('Account status','disabled',{'false':'Active','true':'Disabled'},data.disabled)}
    <button type="submit" class="red">Save permissions</button>${formError}</form>`);
  bindForm($('#manageUser'),async update=>{
    await api('users/'+data.id,'PUT',{role:update.role,disabled:update.disabled==='true'});
    closeModal();
    loadUsers();
  });
}

function replaceMedia(id,title) {
  showModal('Replace '+title,`<form id="replaceMedia"><label class="field">Replacement file<input type="file" name="file" required accept="${fileAccept}"></label>
    <p id="replaceProgress" role="status"></p><button type="submit" class="red">Replace file</button>${formError}</form>`);
  bindForm($('#replaceMedia'),async data=>{
    const file=data.file;
    const progress=$('#replaceProgress');
    if (!file || file.size>state().maxUpload) throw new Error('Choose a file within the upload limit.');
    progress.textContent='Uploading…';
    await jsonResponse(await fetch('/api/media/'+id+'/replacement',{method:'POST',headers:{
      'Content-Type':file.type,'X-Filename':encodeURIComponent(file.name)},body:file}));
    closeModal();
    loadLibrary();
  });
}

const actions = {
  close:closeModal, retry:init, home:()=>navigate('Home'), browse:()=>navigate('Tools'), help:()=>navigate('Help'),
  settings:()=>navigate('Settings'), auth:()=>authForm(), 'auth-page':()=>{settings.returnTo=settings.page;authForm();},
  register:()=>authForm('register'), forgot:()=>authForm('forgot'),
  checkout, activate, quick:data=>quickEditor(Number(data.id)),
  guide:data=>guide(data.question),
  theme:()=>setPreferences(document.body.classList.contains('light')?'dark':'light',currentCurrency()),
  application:data=>application(allApps().find(a=>a.id===Number(data.id))),
  logout:async()=>{
    await api('auth','POST',{action:'logout'});await Promise.all([reloadSession(),reloadPublic()]);navigate('Home');
  },
  'record-new':data=>recordForm(data.kind),
  'record-page':data=>{
    const offset=Number(data.offset);
    if(settings.page!=='Admin') return drawRecords(data.kind,settings.page,offset);
    if(data.kind==='media') return loadLibrary(offset);
    if(data.kind==='users') return loadUsers(offset);
    if(data.kind==='audit') return loadAudit(offset);
    if(data.kind==='admin-orders') return loadAdminOrders(offset);
    if(data.kind==='admin-payments') return loadPayments(offset);
    return adminRecords(data.kind,offset);
  },
  'record-delete':data=>confirmChange('Delete this record?',()=>removeRecord(data.kind,data.id)),
  'team-members':data=>teamMembers(data.id,data.title,data.role),
  'member-role':async data=>{
    await api('teams/'+data.team+'/members/'+data.id,'PUT',{role:data.role});await teamMembers(data.team,data.title,data.self);
  },
  'member-remove':data=>confirmChange('Remove this member?',async()=>{
    await api('teams/'+data.team+'/members/'+data.id,'DELETE');drawRecords('teams','Team');
  }),
  'accept-invite':async()=>{
    await api('teams/invitations/accept','POST',{token:settings.invite});settings.invite='';navigate('Team');
  },
  rename:data=>renameFile(data.kind,data.id,data.title),
  'copy-media':async data=>{
    if(navigator.clipboard) {
      await navigator.clipboard.writeText(data.url);
      statusLine('Media URL copied');
    } else showModal('Media URL',field('Copy this URL','url',data.url,'text','readonly'));
  },
  'replace-media':data=>replaceMedia(data.id,data.title),
  'manage-user':manageUser,
  'payment-review':data=>confirmChange('Mark this payment '+data.status+'?',async()=>{
    await api('admin/payments/'+data.id,'PUT',{status:data.status});await loadPayments();
  }),
  'admin-tab':data=>{adminTab=data.tab;return adminPage();},
  'app-new':()=>appForm(),
  'app-edit':data=>appForm(settings.admin.payload.apps.find(a=>a.id===Number(data.id))),
  'app-duplicate':async data=>{
    const next=structuredClone(settings.admin.payload);
    const original=next.apps.find(a=>a.id===Number(data.id));
    const copy={...original,id:Date.now(),name:original.name.slice(0,112)+' (copy)',status:'unpublished',enabled:false,
      children:original.id===4?structuredClone(next.studioEditors):original.children};
    next.apps.push(copy);await saveConfiguration(next);drawApplications();
  },
  'app-move':async data=>{
    const next=structuredClone(settings.admin.payload);
    move(next.apps,Number(data.index),Number(data.direction));await saveConfiguration(next);drawApplications();
  },
  'app-delete':data=>confirmChange('Remove this application?',async()=>{
    const next=structuredClone(settings.admin.payload);
    next.apps=next.apps.filter(a=>a.id!==Number(data.id));await saveConfiguration(next);drawApplications();
  }),
  'category-delete':data=>confirmChange('Remove this category?',async()=>{
    const next=structuredClone(settings.admin.payload);
    next.categories=next.categories.filter(c=>c.id!==data.id);
    next.apps.forEach(app=>{if(app.category===data.id)app.category='';});await saveConfiguration(next);drawApplications();
  }),
  'child-add':()=>{draft=applicationDraft();draft.children.push({name:'',kind:'',desc:'',url:'',image:'',status:'unpublished'});drawAppForm();},
  'child-remove':data=>{draft=applicationDraft();draft.children.splice(Number(data.index),1);drawAppForm();},
  'app-preview':()=>application(applicationDraft(),true),
  'app-cancel':()=>{draft=null;$('#appForm').replaceChildren();},
  'section-add':()=>$('#websiteSections').insertAdjacentHTML('beforeend',websiteSection()),
  'section-remove':(_data,control)=>control.closest('.website-section').remove(),
  'section-up':(_data,control)=>{
    const row=control.closest('.website-section');if(row.previousElementSibling)row.previousElementSibling.before(row);
  },
  'section-down':(_data,control)=>{
    const row=control.closest('.website-section');if(row.nextElementSibling)row.nextElementSibling.after(row);
  },
};

document.addEventListener('click',async event=>{
  const navigationButton=event.target.closest('[data-nav]');
  if(navigationButton) return navigate(navigationButton.dataset.nav);
  const control=event.target.closest('[data-action]');
  const action=control && actions[control.dataset.action];
  if(!action || control.disabled) return;
  control.disabled=true;
  try{await action(control.dataset,control);}
  catch(error){
    if(!modal.classList.contains('hidden') && $('#dialogError')) $('#dialogError').textContent=error.message;
    else notice(error);
  } finally {control.disabled=false;}
});

init();
