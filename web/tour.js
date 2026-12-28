const paths = [
  [
    ['Read API docs', 'Compare payloads and database columns by hand.'],
    ['Map fields', 'Agree on what each name and type means.'],
    ['Write an adapter', 'Code conversions for dates, IDs and amounts.'],
    ['Test and release', 'Build fixtures and coordinate the release.'],
    ['Maintain scripts', 'Track down failures after a contract changes.']
  ],
  [
    ['Discover schemas', 'Inspect versioned fields side by side.'],
    ['Review matches', 'Correct suggestions and resolve unknowns.'],
    ['Generate an adapter', 'Save a versioned set of conversion rules.'],
    ['Validate and approve', 'Replay records before authorizing a release.'],
    ['Monitor changes', 'Trace transfers and test repairs in isolation.']
  ]
]
const steps = document.querySelector('.steps')
const methods = [...document.querySelectorAll('.compare button')]
function compare(index) {
  methods.forEach((el,i) => el.setAttribute('aria-pressed', String(index===i)))
  steps.classList.toggle('manual',!index)
  steps.innerHTML = paths[index].map(([title,body],i) =>
    '<li style="animation-delay:'+i*.05+'s"><strong>'+title+'</strong><p>'+body+'</p></li>').join('')
}
methods.forEach((el,i) => el.addEventListener('click', () => compare(i)))
compare(1)
const observer = new IntersectionObserver(entries => {
  for(const entry of entries) if (entry.isIntersecting) {
    entry.target.classList.add('ready')
    observer.unobserve(entry.target)
  }
},{rootMargin:'0px 0px -4%'})
document.querySelectorAll('.reveal').forEach(el => observer.observe(el))
