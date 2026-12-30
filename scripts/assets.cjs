// Optional maintainer step. The generated CSS and SVG sprite ship with MailRelay.
const { execFileSync } = require('child_process');
const fs = require('fs');
const lucide = require('../.tools/node_modules/lucide');
const names = `book-open languages check settings shield-check activity clock-3 refresh-cw flask-conical
  radio play pause mail workflow scroll-text reply forward plus pencil trash-2
  arrow-right x plug log-out search bold italic underline list list-ordered link image remove-formatting
  eye chevron-down circle-help separator-horizontal download upload library bookmark-plus calendar-days
  chart-column copy chevron-right triangle-alert circle-check rotate-ccw arrow-left bell`.trim().split(/\s+/);
const symbols = names.map(id => {
  const key = id.replace(/(^|-)(.)/g, (_, sep, char) => char.toUpperCase());
  const paths = lucide[key][2].map(([tag,attrs]) =>
    `<${tag} ${Object.entries(attrs).map(([k,v]) => `${k}="${v}"`).join(' ')}/>`).join('');
  return `<symbol id="${id}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round">${paths}</symbol>`;
});
fs.writeFileSync('static/icons.svg', `<svg xmlns="http://www.w3.org/2000/svg">\n${symbols.join('\n')}\n</svg>\n`);
execFileSync(process.execPath, [
  '.tools/node_modules/tailwindcss/lib/cli.js','--content','./static/*.{html,js}',
  '--minify','-o','static/tailwind.css'
],{stdio:'inherit'});
for(const pkg of ['tailwindcss','lucide']) {
  fs.copyFileSync(`.tools/node_modules/${pkg}/LICENSE`, `static/LICENSE-${pkg}.txt`);
}
