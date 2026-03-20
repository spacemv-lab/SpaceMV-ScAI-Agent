const normalizeBase = (value?: string): string => {
    if (!value) {
        return ''
    }
    return value.trim().replace(/\/+$/, '')
}

const API_BASE_URL = normalizeBase(import.meta.env.VITE_API_URL)
const WS_BASE_URL = normalizeBase(import.meta.env.VITE_WS_URL)

export const buildApiUrl = (path: string): string => {
    if (/^https?:\/\//i.test(path)) {
        return path
    }

    const normalizedPath = path.startsWith('/') ? path : `/${path}`
    if (!API_BASE_URL) {
        return normalizedPath
    }

    // Avoid duplicate /api prefix when VITE_API_URL already ends with /api.
    if (API_BASE_URL.endsWith('/api') && normalizedPath.startsWith('/api/')) {
        return `${API_BASE_URL}${normalizedPath.slice(4)}`
    }

    return `${API_BASE_URL}${normalizedPath}`
}

const deriveWsBaseFromApi = (): string => {
    if (!API_BASE_URL) {
        return ''
    }

    try {
        const url = new URL(API_BASE_URL)
        const protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
        return `${protocol}//${url.host}`
    } catch {
        return ''
    }
}

export const buildWebSocketUrl = (path: string): string => {
    const normalizedPath = path.startsWith('/') ? path : `/${path}`

    const wsBase =
        WS_BASE_URL ||
        deriveWsBaseFromApi() ||
        `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${
            import.meta.env.DEV ? `${window.location.hostname}:8000` : window.location.host
        }`

    return `${wsBase}${normalizedPath}`
}
