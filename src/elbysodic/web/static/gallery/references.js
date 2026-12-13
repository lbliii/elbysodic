// The same panel and navigation run with local data and no network access.
import { setupGuide } from '../elbysodic-reference.js?v=system-2';
const { variant } = window.frameElement.example;
const main = document.querySelector('#example');
const cards = [
  {
    title: 'Rogue',
    kind: 'Character',
    subtitle: 'Careful hands, reckless heart.',
    image: main.querySelector('.elbysodic-post__poster-media img')?.src,
    summary: 'Power-stealing brawler with a careful heart.',
    traits: ['Mutant', 'X-Men', 'Academy'],
    note: 'Open plot · Borrowed memories',
  },
  {
    title: 'Danger Room',
    kind: 'Location',
    summary: 'A training room beneath the school. Someone has left the simulation running.',
  },
  {
    title: 'Borrowed memories',
    kind: 'Plot hook',
    summary:
      'Someone else remembers the night the perimeter failed, right down to the song on the radio.',
  },
];
const links = new Map();
cards.forEach((card, key) => {
  const link = document.createElement('a');
  link.href = '#';
  link.hidden = true;
  link.textContent = card.title;
  main.append(link);
  links.set(link, { ...card, key, href: '#' });
});
let first = true;
function load(card, signal) {
  if (first && variant === 'retry') {
    first = false;
    throw Error('Offline example');
  }
  if (variant === 'loading')
    return new Promise((_, reject) =>
      signal.addEventListener('abort', () => reject(signal.reason), { once: true }),
    );
  return card;
}
setupGuide(document.querySelector('#ribbon-search'), (link) => links.get(link), load)(main);
window.addEventListener('load', () => {
  main.querySelector('[data-reference-guide]').click();
  if (variant)
    main.querySelectorAll('[data-reference-list] button')[variant === 'place' ? 1 : 0].click();
});
