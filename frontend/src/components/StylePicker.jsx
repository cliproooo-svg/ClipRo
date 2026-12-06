import { IconCheck } from './Icons.jsx'

const FONT_BY_STYLE = {
  viral: '"Arial Black", "Segoe UI", sans-serif',
  hype: 'Impact, "Arial Black", sans-serif',
  clean: '"Segoe UI", system-ui, sans-serif',
  neon: 'Bahnschrift, "Segoe UI", sans-serif',
  cinema: 'Georgia, "Times New Roman", serif',
  podcast: 'Arial, "Segoe UI", sans-serif',
  retro: '"Trebuchet MS", "Segoe UI", sans-serif',
}

export default function StylePicker({ styles, value, onChange }) {
  return (
    <div className="style-grid" role="radiogroup" aria-label="Stil de editare">
      {styles.map((style) => {
        const active = value === style.id
        const words = style.sample.split(' ')
        const last = words.pop()
        return (
          <button
            type="button"
            key={style.id}
            role="radio"
            aria-checked={active}
            className={`style-card${active ? ' is-active' : ''}`}
            style={{ '--accent': style.accent, '--accent2': style.accent2 }}
            onClick={() => onChange(style.id)}
          >
            <span className="style-badge">{style.badge}</span>
            <span
              className="style-sample"
              style={{
                fontFamily: FONT_BY_STYLE[style.id] || 'inherit',
                textTransform: style.uppercase ? 'uppercase' : 'none',
              }}
            >
              {words.join(' ')} <em>{last}</em>
            </span>
            <span className="style-meta">
              <strong>{style.name}</strong>
              <small>{style.tagline}</small>
            </span>
            <span className="style-check"><IconCheck width={14} height={14} /></span>
          </button>
        )
      })}
    </div>
  )
}
