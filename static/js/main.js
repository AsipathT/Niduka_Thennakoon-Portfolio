/**
 * main.js – Niduka Thennakoon Portfolio
 * Handles: theme toggle, mobile nav, typing effect, scroll progress bar,
 *          scroll-reveal, stats count-up, Odoo module map, project filter,
 *          contact form AJAX, active nav link on scroll, footer year.
 */

(function () {
  'use strict';

  /* ── Helpers ──────────────────────────────────────────────────────────── */
  const $  = (sel, ctx = document) => ctx.querySelector(sel);
  const $$ = (sel, ctx = document) => [...ctx.querySelectorAll(sel)];
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ── Theme toggle ─────────────────────────────────────────────────────── */
  const html        = document.documentElement;
  const themeToggle = $('#theme-toggle');

  const savedTheme = localStorage.getItem('theme') || 'dark';
  html.setAttribute('data-theme', savedTheme);

  themeToggle?.addEventListener('click', () => {
    const current = html.getAttribute('data-theme');
    const next    = current === 'dark' ? 'light' : 'dark';
    html.setAttribute('data-theme', next);
    localStorage.setItem('theme', next);
  });

  /* ── Mobile nav ───────────────────────────────────────────────────────── */
  const navToggle  = $('#nav-toggle');
  const mobileMenu = $('#mobile-menu');

  navToggle?.addEventListener('click', () => {
    const isOpen = mobileMenu.classList.toggle('open');
    navToggle.setAttribute('aria-expanded', String(isOpen));
    mobileMenu.setAttribute('aria-hidden', String(!isOpen));
    $$('a, button', mobileMenu).forEach(el =>
      el.setAttribute('tabindex', isOpen ? '0' : '-1')
    );
  });

  $$('a', mobileMenu).forEach(link => {
    link.addEventListener('click', () => {
      mobileMenu.classList.remove('open');
      navToggle?.setAttribute('aria-expanded', 'false');
      mobileMenu.setAttribute('aria-hidden', 'true');
      $$('a, button', mobileMenu).forEach(el => el.setAttribute('tabindex', '-1'));
    });
  });

  /* ── Scroll progress bar ──────────────────────────────────────────────── */
  const progressBar = $('#scroll-progress');
  if (progressBar) {
    let ticking = false;
    const updateProgress = () => {
      const doc = document.documentElement;
      const max = doc.scrollHeight - doc.clientHeight;
      const pct = max > 0 ? Math.min(100, (window.scrollY / max) * 100) : 0;
      progressBar.style.width = `${pct}%`;
      ticking = false;
    };
    window.addEventListener('scroll', () => {
      if (!ticking) {
        window.requestAnimationFrame(updateProgress);
        ticking = true;
      }
    }, { passive: true });
    updateProgress();
  }

  /* ── Typing effect ────────────────────────────────────────────────────── */
  const typedEl = $('#typed-text');
  let roles = [
    'Odoo Developer',
    'ERP Implementation Specialist',
    'Python Backend Engineer',
  ];
  if (typedEl?.dataset.roles) {
    try {
      const parsed = JSON.parse(typedEl.dataset.roles);
      if (Array.isArray(parsed) && parsed.length) roles = parsed;
    } catch {
      // keep default roles
    }
  }

  if (typedEl && !reducedMotion) {
    let roleIdx = 0;
    let charIdx = 0;
    let deleting = false;
    const typeSpeed   = 75;
    const deleteSpeed = 38;
    const pauseAfter  = 1800;

    function type() {
      const current = roles[roleIdx];
      if (!deleting) {
        typedEl.textContent = current.slice(0, charIdx + 1);
        charIdx++;
        if (charIdx === current.length) {
          deleting = true;
          setTimeout(type, pauseAfter);
          return;
        }
      } else {
        typedEl.textContent = current.slice(0, charIdx - 1);
        charIdx--;
        if (charIdx === 0) {
          deleting = false;
          roleIdx  = (roleIdx + 1) % roles.length;
        }
      }
      setTimeout(type, deleting ? deleteSpeed : typeSpeed);
    }
    setTimeout(type, 600);
  }

  /* ── Scroll-reveal (IntersectionObserver) ─────────────────────────────── */
  const revealEls = $$('.reveal');
  if (reducedMotion) {
    revealEls.forEach(el => el.classList.add('visible'));
  } else {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach(entry => {
          if (entry.isIntersecting) {
            entry.target.classList.add('visible');
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.1 }
    );
    revealEls.forEach(el => observer.observe(el));
  }

  /* ── Stats count-up animation ─────────────────────────────────────────── */
  const statsSection = $('#stats');
  const statValues   = $$('.stat-value[data-target]');

  function animateStat(el) {
    const raw    = el.dataset.target || '';
    const match  = raw.match(/^(\d+(?:\.\d+)?)(.*)$/);
    if (!match) return;
    const target   = parseFloat(match[1]);
    const suffix   = match[2] || '';
    const decimals = match[1].includes('.') ? match[1].split('.')[1].length : 0;

    if (reducedMotion) {
      el.textContent = raw;
      return;
    }

    const duration = 900;
    const start    = performance.now();

    function frame(now) {
      const t      = Math.min(1, (now - start) / duration);
      const eased  = 1 - Math.pow(1 - t, 3);
      const val    = (target * eased).toFixed(decimals);
      el.textContent = `${val}${suffix}`;
      if (t < 1) {
        requestAnimationFrame(frame);
      } else {
        el.textContent = raw; // exact final value from site_config.json
      }
    }
    requestAnimationFrame(frame);
  }

  if (statsSection && statValues.length) {
    if (reducedMotion) {
      statValues.forEach(animateStat);
    } else {
      const statsObserver = new IntersectionObserver(
        (entries) => {
          entries.forEach(entry => {
            if (entry.isIntersecting) {
              statValues.forEach(animateStat);
              statsObserver.unobserve(entry.target);
            }
          });
        },
        { threshold: 0.25 }
      );
      statsObserver.observe(statsSection);
    }
  }

  /* ── Active nav link on scroll ────────────────────────────────────────── */
  const sections = $$('section[id]');
  const navLinks = $$('.nav-links .nav-link');

  const sectionObserver = new IntersectionObserver(
    (entries) => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          navLinks.forEach(link => {
            const href = link.getAttribute('href') || '';
            link.classList.toggle('active', href.endsWith(`#${entry.target.id}`));
          });
        }
      });
    },
    { rootMargin: `-${getComputedStyle(html).getPropertyValue('--nav-h')} 0px -55% 0px` }
  );
  sections.forEach(s => sectionObserver.observe(s));

  /* ── Interactive Hero ERP Workflow ───────────────────────────────────── */
  const flowNodes     = $$('.erp-flow-svg .flow-node');
  const erpStepBadge  = $('#erp-step-badge');
  const erpStepDesc   = $('#erp-step-desc');

  function activateFlowNode(node) {
    flowNodes.forEach(n => n.classList.remove('active'));
    node.classList.add('active');
    if (erpStepBadge) erpStepBadge.textContent = node.dataset.step || '';
    if (erpStepDesc)  erpStepDesc.textContent  = node.dataset.desc || '';
  }

  flowNodes.forEach(node => {
    node.addEventListener('mouseenter', () => activateFlowNode(node));
    node.addEventListener('focus',      () => activateFlowNode(node));
    node.addEventListener('click',      () => activateFlowNode(node));
    node.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        activateFlowNode(node);
      }
    });
  });

  /* ── Interactive Odoo Module Map ──────────────────────────────────────── */
  const moduleTiles    = $$('.module-tile');
  const modTitleEl     = $('#module-detail-title');
  const modProjectsEl  = $('#module-detail-projects');
  const modSummaryEl   = $('#module-detail-summary');

  function selectModuleTile(tile) {
    moduleTiles.forEach(btn => {
      const isSelected = btn === tile;
      btn.classList.toggle('active', isSelected);
      btn.setAttribute('aria-expanded', String(isSelected));
    });
    if (modTitleEl)    modTitleEl.textContent    = tile.dataset.title || '';
    if (modProjectsEl) modProjectsEl.textContent = tile.dataset.projects || '';
    if (modSummaryEl)  modSummaryEl.textContent  = tile.dataset.summary || '';
  }

  moduleTiles.forEach(tile => {
    tile.addEventListener('click', () => selectModuleTile(tile));
    tile.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        selectModuleTile(tile);
      }
    });
  });

  /* ── Project filters ──────────────────────────────────────────────────── */
  const categoryBtns = $$('.category-filter');
  const techBtns     = $$('.tech-filter');
  const projectCards = $$('.project-card');
  let activeCategory = 'all';
  let activeTech = 'all';

  function updateProjectCards() {
    projectCards.forEach(card => {
      const tech = JSON.parse(card.dataset.tech || '[]');
      const show = (activeCategory === 'all' || card.dataset.category === activeCategory)
        && (activeTech === 'all' || tech.includes(activeTech));
      card.setAttribute('aria-hidden', String(!show));
      card.style.pointerEvents = show ? '' : 'none';
    });
  }

  function activateFilter(buttons, selected) {
    buttons.forEach(button => {
      const active = button === selected;
      button.classList.toggle('active', active);
      button.setAttribute('aria-pressed', String(active));
    });
  }

  categoryBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      activeCategory = btn.dataset.categoryFilter;
      activateFilter(categoryBtns, btn);
      updateProjectCards();
    });
  });

  techBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      activeTech = btn.dataset.techFilter;
      activateFilter(techBtns, btn);
      updateProjectCards();
    });
  });

  /* ── Skills tabs ──────────────────────────────────────────────────────── */
  const skillTabs = $$('.skill-tab');
  const skillGroups = $$('.skill-category[data-skill-group]');
  const skillsPanel = $('#skills-panel');

  function activateSkillTab(tab, moveFocus) {
    const selected = tab.dataset.skillTab;
    skillTabs.forEach(button => {
      const active = button === tab;
      button.classList.toggle('active', active);
      button.setAttribute('aria-selected', String(active));
      button.tabIndex = active ? 0 : -1;
    });
    skillGroups.forEach(group => {
      group.hidden = group.dataset.skillGroup !== selected;
    });
    skillsPanel?.setAttribute('aria-labelledby', tab.id);
    if (moveFocus) tab.focus();
  }

  skillTabs.forEach((tab, index) => {
    tab.addEventListener('click', () => activateSkillTab(tab, false));
    tab.addEventListener('keydown', event => {
      let nextIndex = index;
      if (event.key === 'ArrowRight') nextIndex = (index + 1) % skillTabs.length;
      else if (event.key === 'ArrowLeft') nextIndex = (index - 1 + skillTabs.length) % skillTabs.length;
      else if (event.key === 'Home') nextIndex = 0;
      else if (event.key === 'End') nextIndex = skillTabs.length - 1;
      else return;
      event.preventDefault();
      activateSkillTab(skillTabs[nextIndex], true);
    });
  });

  /* ── Contact form (AJAX) ──────────────────────────────────────────────── */
  const form      = $('#contact-form');
  const statusBox = $('#form-status');
  const submitBtn = $('#submit-btn');

  function setFieldError(input, msg) {
    const errorEl = input.closest('.form-group')?.querySelector('.field-error');
    if (errorEl) errorEl.textContent = msg;
    if (msg) input.classList.add('invalid');
    else     input.classList.remove('invalid');
  }

  function validateForm(data) {
    let valid = true;
    const name    = form.querySelector('#name');
    const email   = form.querySelector('#email');
    const message = form.querySelector('#message');

    [name, email, message].forEach(el => setFieldError(el, ''));

    if (!data.name.trim()) {
      setFieldError(name, 'Name is required.');
      valid = false;
    }
    if (!data.email.trim() || !data.email.includes('@')) {
      setFieldError(email, 'A valid email address is required.');
      valid = false;
    }
    if (!data.message.trim()) {
      setFieldError(message, 'Message cannot be empty.');
      valid = false;
    }
    return valid;
  }

  form?.addEventListener('submit', async (e) => {
    e.preventDefault();

    const data = {
      name:    form.querySelector('#name').value,
      email:   form.querySelector('#email').value,
      message: form.querySelector('#message').value,
      botcheck: form.querySelector('#botcheck')?.value || '',
    };

    if (!validateForm(data)) return;

    const btnText    = submitBtn.querySelector('.btn-text');
    const btnSpinner = submitBtn.querySelector('.btn-spinner');
    btnText.textContent = 'Sending…';
    btnSpinner.classList.remove('hidden');
    submitBtn.disabled = true;

    statusBox.className = 'form-status hidden';
    statusBox.textContent = '';

    try {
      const formData = new FormData(form);
      const res = await fetch(form.action || 'https://api.web3forms.com/submit', {
        method: 'POST',
        headers: { 'Accept': 'application/json' },
        body: formData,
      });
      const json = await res.json();

      if (json.success || json.ok) {
        statusBox.textContent = json.message || 'Message sent!';
        statusBox.className   = 'form-status success';
        form.reset();
      } else {
        const msg = json.message || 'Something went wrong. Please try again.';
        statusBox.textContent = msg;
        statusBox.className   = 'form-status error';
      }
    } catch {
      statusBox.textContent = 'Network error. Please try again.';
      statusBox.className   = 'form-status error';
    } finally {
      btnText.textContent = 'Send Message';
      btnSpinner.classList.add('hidden');
      submitBtn.disabled  = false;
    }
  });

  /* ── Footer year ──────────────────────────────────────────────────────── */
  const yearEl = $('#footer-year');
  if (yearEl) yearEl.textContent = new Date().getFullYear();

})();
