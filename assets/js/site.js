(function () {
  'use strict';

  const root = document.documentElement;
  const isZh = (root.lang || '').toLowerCase().startsWith('zh');
  const toggle = document.getElementById('theme-toggle');
  if (toggle) {
    const system = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)');

    function updateTheme() {
      const dark = root.dataset.theme
        ? root.dataset.theme === 'dark'
        : root.dataset.autoDark === 'true' && system && system.matches;
      toggle.setAttribute('aria-pressed', String(Boolean(dark)));
    }

    updateTheme();
    toggle.hidden = false;
    toggle.addEventListener('click', function () {
      const theme = toggle.getAttribute('aria-pressed') === 'true' ? 'light' : 'dark';
      root.dataset.theme = theme;
      updateTheme();
      try { localStorage.setItem('theme', theme); } catch (error) {
        // The preference still applies for this page when storage is blocked.
      }
    });
    if (system && system.addEventListener) system.addEventListener('change', updateTheme);
    else if (system && system.addListener) system.addListener(updateTheme);
  }

  const copy = document.querySelector('.copy-email-btn');
  if (copy) {
    const toast = document.querySelector('.copy-toast');
    const email = copy.dataset.email;
    const originalLabel = copy.getAttribute('aria-label');
    const originalTitle = copy.title;
    const copied = isZh ? '已复制' : 'Copied';
    const failed = isZh ? '复制失败' : 'Copy failed';
    let timer;

    function feedback(success) {
      clearTimeout(timer);
      const message = success ? copied : failed;
      copy.classList.toggle('copied', success);
      copy.setAttribute('aria-label', message);
      copy.title = toast.textContent = message;
      timer = setTimeout(function () {
        copy.classList.remove('copied');
        copy.setAttribute('aria-label', originalLabel);
        copy.title = originalTitle;
        toast.textContent = '';
      }, 1800);
    }

    function fallback() {
      const field = document.createElement('textarea');
      field.value = email;
      field.readOnly = true;
      field.style.cssText = 'position:fixed;top:0;left:0;opacity:0';
      document.body.appendChild(field);
      field.select();
      try { feedback(document.execCommand('copy')); }
      catch (error) { feedback(false); }
      field.remove();
      copy.focus({ preventScroll: true });
    }

    copy.hidden = false;
    copy.addEventListener('click', function () {
      if (!navigator.clipboard || !navigator.clipboard.writeText) return fallback();
      navigator.clipboard.writeText(email).then(function () { feedback(true); }, fallback);
    });
  }

  const topButton = document.getElementById('back-to-top');
  if (topButton) {
    topButton.hidden = false;
    topButton.addEventListener('click', function () { window.scrollTo(0, 0); });
  }

  const nav = document.querySelector('.site-nav');
  const sections = [];
  if (nav) {
    nav.querySelectorAll('a').forEach(function (link) {
      const id = link.hash.slice(1);
      const target = document.getElementById(id);
      if (target) {
        sections.push({ link: link, target: target });
      }
    });
  }

  const language = document.querySelector('.lang-toggle');
  if (language && nav) {
    language.addEventListener('click', function () {
      const current = nav.querySelector('a[aria-current="location"]');
      language.hash = current && window.scrollY > 120 ? current.hash : '';
    });
  }

  let active;
  let pending = false;
  function refresh() {
    pending = false;
    if (topButton) topButton.classList.toggle('visible', window.scrollY > 420);
    if (!sections.length) return;

    const bottom = window.scrollY > 0 && window.scrollY + window.innerHeight >= root.scrollHeight - 2;
    const line = Math.max(70, window.innerHeight * 0.2);
    let current = sections[0];
    sections.forEach(function (section) {
      if (bottom || section.target.getBoundingClientRect().top <= line) current = section;
    });
    if (active === current.link) return;
    if (active) active.removeAttribute('aria-current');
    active = current.link;
    active.setAttribute('aria-current', 'location');
    if (nav.scrollWidth > nav.clientWidth) {
      nav.scrollLeft = active.offsetLeft - (nav.clientWidth - active.offsetWidth) / 2;
    }
  }

  function schedule() {
    if (!pending) {
      pending = true;
      window.requestAnimationFrame(refresh);
    }
  }

  if (sections.length && 'IntersectionObserver' in window) {
    const observer = new IntersectionObserver(schedule, { rootMargin: '0px 0px -50% 0px' });
    sections.forEach(function (section) { observer.observe(section.target); });
  }
  // Also handle fast jumps, the page boundary and browsers without observers.
  if (topButton || sections.length) {
    window.addEventListener('scroll', schedule, { passive: true });
    window.addEventListener('resize', schedule);
    window.addEventListener('load', schedule);
    refresh();
  }

  // Enhance the lists rendered by kramdown independently of the sidebar.
  const main = document.querySelector('main.site-main');
  if (!main) return;

  if (isZh) {
    function translateHeading(selector, title) {
      const heading = main.querySelector(selector);
      if (!heading) return;
      const text = Array.from(heading.childNodes).find(node => node.nodeType === Node.TEXT_NODE && node.data.trim());
      if (text) text.data = title;
    }
    translateHeading('#publications', '发表论文');
    translateHeading('#working-papers', '工作论文');
    const note = main.querySelector('#publications + p');
    if (note && note.textContent.trim().startsWith('Note:')) {
      note.innerHTML = '注：<strong>*</strong> 表示通讯作者，<strong>#</strong> 表示作者贡献相同。';
    }
  }

  const papers = main.querySelector('#working-papers + ol');
  function addCount(id, list) {
    const heading = main.querySelector(id);
    if (!heading || !list || heading.querySelector('.section-count')) return;
    const count = document.createElement('span');
    count.className = 'section-count';
    count.textContent = list.querySelectorAll(':scope > li').length;
    heading.appendChild(count);
  }
  addCount('#publications', main.querySelector('#publications + p + ol, #publications + ol'));
  addCount('#working-papers', papers);

  const statuses = new Map([
    ['under review', 'status-review'],
    ['submitted', 'status-submitted'],
    ['working paper', 'status-working']
  ]);
  if (papers) {
    papers.querySelectorAll(':scope > li').forEach(function (item) {
      const labels = item.querySelectorAll('em');
      const label = labels[labels.length - 1];
      if (!label) return;
      const status = statuses.get(label.textContent.trim().toLowerCase());
      if (!status) return;
      label.classList.add('status-badge', status);
      const next = label.nextSibling;
      if (next && next.nodeType === Node.TEXT_NODE && next.data.trim() === '.') next.remove();
    });
  }

  main.querySelectorAll('#presentations + ul ul li strong').forEach(function (label) {
    const text = label.textContent.trim();
    const invited = text === 'Invited Talk' || text === '特邀报告';
    if (!invited && text !== 'Contributed Talk' && text !== '分组报告') return;
    label.classList.add('talk-badge', invited ? 'talk-badge--invited' : 'talk-badge--contributed');
    const next = label.nextSibling;
    if (next && next.nodeType === Node.TEXT_NODE) next.data = next.data.replace(/^[,，]\s*/, ' ');
  });

  main.querySelectorAll('a[href^="http"]').forEach(function (link) {
    if (!link.hasAttribute('target')) link.target = '_blank';
    if (!link.hasAttribute('rel')) link.rel = 'noopener';
  });
}());
