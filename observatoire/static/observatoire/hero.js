/* Vidéo d'introduction : pause/lecture, respect de « réduire les animations », barre de navigation. */
(() => {
  const video = document.getElementById('intro-video');
  const button = document.querySelector('.intro-motion');
  const topbar = document.querySelector('.topbar');
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');

  if (topbar) {
    const update = () => topbar.classList.toggle('scrolled', window.scrollY > 40);
    window.addEventListener('scroll', update, { passive: true });
    update();
  }
  if (!video || !button) return;
  const icon = button.querySelector('[data-motion-icon]');
  const label = button.querySelector('[data-motion-label]');

  function render() {
    const playing = !video.paused;
    icon.textContent = playing ? '❚❚' : '▶';
    label.textContent = playing ? 'Pause' : 'Lire';
    button.setAttribute('aria-label', playing ? "Mettre la vidéo d'introduction en pause" : "Lire la vidéo d'introduction");
  }
  function play() { video.play().catch(() => {}).finally(render); }

  button.addEventListener('click', () => { if (video.paused) play(); else { video.pause(); render(); } });
  video.addEventListener('play', render);
  video.addEventListener('pause', render);
  video.addEventListener('error', () => { button.hidden = true; }, true);
  reduced.addEventListener('change', () => (reduced.matches ? video.pause() : play()));
  if (reduced.matches) video.pause(); else play();
  // La vidéo s'arrête quand l'introduction n'est plus visible (économie de batterie).
  if ('IntersectionObserver' in window) {
    new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) video.pause();
      else if (!reduced.matches && !video.dataset.userPaused) play();
    }, { threshold: 0.15 }).observe(video);
    button.addEventListener('click', () => { video.dataset.userPaused = video.paused ? '1' : ''; });
  }
  button.hidden = false;
})();
