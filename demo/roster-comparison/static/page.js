// The hash names a place, a section inside one, or a part outside them all, which keeps the place shown.
function show(id) {
  const hit = id && document.getElementById(id);
  const target = (hit && hit.closest('.detail'))
    || document.querySelector(hit ? '.detail:not([hidden])' : '.detail');
  document.querySelectorAll('.detail').forEach(d => d.hidden = d !== target);
  document.querySelectorAll('.places a').forEach(a =>
    a.getAttribute('href') === '#' + target.id ? a.setAttribute('aria-current', 'true') : a.removeAttribute('aria-current'));
  if (hit && hit !== target) hit.scrollIntoView();
}
// In one column the place list sits above the detail: bring the chosen place into view.
const oneColumn = matchMedia('(max-width: 48rem)');
addEventListener('hashchange', () => {
  show(decodeURIComponent(location.hash.slice(1)));
  const detail = document.querySelector('.detail:not([hidden])');
  if (oneColumn.matches && location.hash.startsWith('#ocd-') && detail) detail.scrollIntoView();
});
show(decodeURIComponent(location.hash.slice(1)));
