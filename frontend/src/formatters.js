// Etiquetas, tonos y ayudas de formato en español para evitar exponer enums o IDs técnicos en la interfaz.

export const ROL_LABEL = {
  estudiante: 'Estudiante',
  docente: 'Docente',
  admin: 'Administrador',
}

export function etiquetaRol(role) {
  if (!role) return ''
  return ROL_LABEL[String(role).toLowerCase()] || role
}

export const NIVEL_LABEL = {
  principiante: 'Principiante',
  intermedio: 'Intermedio',
  avanzado: 'Avanzado',
}

export const NIVEL_TONE = {
  principiante: 'neutral',
  intermedio: 'warning',
  avanzado: 'moss',
}

export function etiquetaNivel(nivel) {
  if (!nivel) return '--'
  return NIVEL_LABEL[String(nivel).toLowerCase()] || nivel
}

export function tonoNivel(nivel) {
  if (!nivel) return 'neutral'
  return NIVEL_TONE[String(nivel).toLowerCase()] || 'neutral'
}

export const TENDENCIA_LABEL = {
  inicial: 'Sin tendencia',
  mejorando: 'Mejorando',
  estable: 'Estable',
  empeorando: 'En descenso',
  bajando: 'En descenso',
}

export const TENDENCIA_TONE = {
  inicial: 'neutral',
  mejorando: 'moss',
  estable: 'neutral',
  empeorando: 'danger',
  bajando: 'danger',
}

export function etiquetaTendencia(tendencia) {
  if (!tendencia) return 'Sin tendencia'
  return TENDENCIA_LABEL[String(tendencia).toLowerCase()] || tendencia
}

export function tonoTendencia(tendencia) {
  if (!tendencia) return 'neutral'
  return TENDENCIA_TONE[String(tendencia).toLowerCase()] || 'neutral'
}

export const PERFIL_VELOCIDAD_LABEL = {
  fluido: 'Fluido y preciso',
  reflexivo: 'Reflexivo y preciso',
  impulsivo: 'Respuestas apresuradas',
  bloqueado: 'Dificultad conceptual',
  equilibrado: 'Ritmo equilibrado',
  sin_datos: 'Sin datos de tiempo',
}

export const PERFIL_VELOCIDAD_TONE = {
  fluido: 'moss',
  reflexivo: 'moss',
  impulsivo: 'danger',
  bloqueado: 'clay',
  equilibrado: 'neutral',
  sin_datos: 'neutral',
}

export function etiquetaPerfilVelocidad(perfil) {
  if (!perfil) return 'Sin datos de tiempo'
  return PERFIL_VELOCIDAD_LABEL[String(perfil).toLowerCase()] || perfil
}

export function tonoPerfilVelocidad(perfil) {
  if (!perfil) return 'neutral'
  return PERFIL_VELOCIDAD_TONE[String(perfil).toLowerCase()] || 'neutral'
}

export const SEVERIDAD_LABEL = {
  alta: 'Alta',
  media: 'Media',
  baja: 'Baja',
}

export const SEVERIDAD_TONE = {
  alta: 'danger',
  media: 'warning',
  baja: 'neutral',
}

export function etiquetaSeveridad(severidad) {
  if (!severidad) return 'Media'
  return SEVERIDAD_LABEL[String(severidad).toLowerCase()] || severidad
}

export function tonoSeveridad(severidad) {
  if (!severidad) return 'neutral'
  return SEVERIDAD_TONE[String(severidad).toLowerCase()] || 'neutral'
}

export const ESTADO_TEMA_LABEL = {
  dominado: 'Dominado',
  en_proceso: 'En proceso',
  reforzar: 'Reforzar',
}

export const ESTADO_TEMA_TONE = {
  dominado: 'moss',
  en_proceso: 'warning',
  reforzar: 'danger',
}

export function etiquetaEstadoTema(estado) {
  if (!estado) return 'En proceso'
  return ESTADO_TEMA_LABEL[String(estado).toLowerCase()] || estado
}

export function tonoEstadoTema(estado) {
  if (!estado) return 'neutral'
  return ESTADO_TEMA_TONE[String(estado).toLowerCase()] || 'neutral'
}

export const INSIGNIA_LABEL = {
  puntuacion_perfecta: 'Puntuación perfecta',
  racha_3_dias: 'Racha de 3 días',
  racha_7_dias: 'Racha de 7 días',
  mejora_30pts: 'Gran mejora (+30 pts)',
  consistencia: 'Constancia',
}

export function etiquetaInsignia(slug) {
  if (!slug) return ''
  const clave = String(slug).toLowerCase()
  if (INSIGNIA_LABEL[clave]) return INSIGNIA_LABEL[clave]
  return String(slug).replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase())
}

export const ORIGEN_LABEL = {
  juego_en_vivo: 'Juego en vivo',
  carga_masiva: 'Importado',
  kahoot: 'Kahoot',
  quizizz: 'Quizizz',
  classcraft: 'Classcraft',
}

export function etiquetaOrigen(origen) {
  if (!origen) return 'Práctica'
  return ORIGEN_LABEL[String(origen).toLowerCase()] || 'Práctica'
}

export const PROVEEDORES_IA = [
  {
    value: 'openai',
    label: 'OpenAI',
    necesitaUrl: false,
    urlPlaceholder: '',
    modeloPlaceholder: 'Ej. gpt-4o-mini',
  },
  {
    value: 'anthropic',
    label: 'Anthropic (Claude)',
    necesitaUrl: false,
    urlPlaceholder: '',
    modeloPlaceholder: 'Ej. claude-3-5-haiku-latest',
  },
  {
    value: 'gemini',
    label: 'Google Gemini',
    necesitaUrl: false,
    urlPlaceholder: '',
    modeloPlaceholder: 'Ej. gemini-2.0-flash',
  },
  {
    value: 'local_ollama',
    label: 'Ollama (local)',
    necesitaUrl: true,
    urlPlaceholder: 'Ej. http://127.0.0.1:11434',
    modeloPlaceholder: 'Ej. llama3.2',
  },
  {
    value: 'openai_compatible',
    label: 'Proveedor compatible con OpenAI',
    necesitaUrl: true,
    urlPlaceholder: 'Ej. https://api.groq.com/openai/v1',
    modeloPlaceholder: 'Ej. llama-3.3-70b-versatile',
  },
]

export function plural(n, sing, plur) {
  const num = Number(n) || 0
  return `${num} ${num === 1 ? sing : plur}`
}

export const MATERIAS_COMUNES = [
  'Matemáticas',
  'Lengua y Literatura',
  'Ciencias Naturales',
  'Estudios Sociales',
  'Inglés',
  'Programación',
  'Base de Datos',
  'Otro',
]
