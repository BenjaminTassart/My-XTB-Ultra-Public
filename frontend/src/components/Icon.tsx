
const PATHS: Record<string, string> = {
  info: 'M12 21a9 9 0 1 0 0-18 9 9 0 1 0 0 18ZM12 11v5m0-9v.5',
  arrow: 'm9 6 6 6-6 6',
  plus: 'M12 5v14M5 12h14',
  refresh: 'M20 5v6h-6M4 19v-6h6M5 9a7.5 7.5 0 0 1 13-2l2 4M4 13l2 4a7.5 7.5 0 0 0 13-2',
  bell: 'M6 9a6 6 0 0 1 12 0c0 6 2 6 2 8H4c0-2 2-2 2-8ZM10 20q2 2 4 0',
  file: 'M6 3h8l5 5v13H6zM14 3v5h5M9 12h7M9 16h7',
  chart: 'M3 19V5m0 14h18M7 15l4-5 3 2 6-7',
  filter: 'M3 7h5m5 0h8M3 17h9m5 0h4M8 5h5v4H8zM12 15h5v4h-5z',
  compare: 'M3 7h17l-4-4M21 17H4l4 4',
  check: 'm4 12 5 5L20 6',
  chip: 'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3M19 9h3m-3 6h3',
  radio: 'M5 5a10 10 0 0 0 0 14M19 5a10 10 0 0 1 0 14M8 8a6 6 0 0 0 0 8M16 8a6 6 0 0 1 0 8M12 10a2 2 0 1 0 0 4 2 2 0 1 0 0-4',
  bag: 'M5 7h14l2 14H3L5 7ZM9 10V6a3 3 0 0 1 6 0v4',
  cart: 'M2 4h3l3 12h11l2-9H6M9 19v1m9-1v1',
  health: 'M9 3h6v6h6v6h-6v6H9v-6H3V9h6Z',
  bank: 'M2 9l10-6 10 6H2Zm4 3v6m6-6v6m6-6v6M3 21h18',
  factory: 'M3 21V10l6 3v-3l6 3 1-10h3l2 18ZM7 17h1m4 0h1m4 0h1',
  bolt: 'M14 2 4 14h7l-1 8 10-12h-7Z',
  cube: 'm12 2 9 5v10l-9 5-9-5V7ZM3 7l9 5 9-5m-9 5v10',
  building: 'M3 21h18M5 21V3h9v18m0-12h5v12M8 7h3m-3 4h3m-3 4h3',
  plug: 'M6 9h12v3a6 6 0 0 1-12 0ZM9 3v6m6-6v6m-3 9v3',
  list: 'M8 6h13M8 12h13M8 18h13M3 6h.5M3 12h.5M3 18h.5',
  home: 'M3 11.5 12 4l9 7.5M5.5 10v9.5h13V10',
  search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14ZM20 20l-4-4',
  briefcase: 'M4 8h16v11H4V8ZM9 8V5.5h6V8M4 13h16',
  settings: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM19 12a7 7 0 0 0-.1-1.2l2-1.5-2-3.4-2.3.9a7 7 0 0 0-2-1.2L14.2 3h-4.4l-.4 2.6a7 7 0 0 0-2 1.2l-2.3-.9-2 3.4 2 1.5a7 7 0 0 0 0 2.4l-2 1.5 2 3.4 2.3-.9a7 7 0 0 0 2 1.2l.4 2.6h4.4l.4-2.6a7 7 0 0 0 2-1.2l2.3.9 2-3.4-2-1.5c.1-.4.1-.8.1-1.2Z',
  star: 'M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.8l-5.2 2.8 1-5.8L3.5 9.7l5.9-.9L12 3.5Z',
  close: 'M6 6l12 12M18 6 6 18',
}

export default function Icon({ name, filled = false }: {
  name: string, filled?: boolean
}) {
  return (
    <svg viewBox="0 0 24 24" fill={filled ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="1.7"
         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  )
}
