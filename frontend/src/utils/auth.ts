const AUTH_KEYS = ['userId', 'userName', 'userEmail', 'authToken', 'tokenType'] as const

type AuthKey = (typeof AUTH_KEYS)[number]

export interface AuthSessionData {
    userId: string
    userName: string
    userEmail: string
    authToken: string
    tokenType: string
}

const getSessionStorage = (): Storage | null => {
    try {
        return window.sessionStorage
    } catch {
        return null
    }
}

const getLocalStorage = (): Storage | null => {
    try {
        return window.localStorage
    } catch {
        return null
    }
}

export const bootstrapAuthFromLegacyLocalStorage = (): void => {
    const session = getSessionStorage()
    const local = getLocalStorage()
    if (!session || !local) {
        return
    }

    const hasSessionToken = !!session.getItem('authToken')
    if (hasSessionToken) {
        return
    }

    const localToken = local.getItem('authToken')
    if (!localToken) {
        return
    }

    AUTH_KEYS.forEach((key: AuthKey) => {
        const value = local.getItem(key)
        if (value !== null) {
            session.setItem(key, value)
        }
        local.removeItem(key)
    })
}

export const setAuthSession = (data: AuthSessionData): void => {
    const session = getSessionStorage()
    if (!session) {
        return
    }

    session.setItem('userId', data.userId)
    session.setItem('userName', data.userName)
    session.setItem('userEmail', data.userEmail)
    session.setItem('authToken', data.authToken)
    session.setItem('tokenType', data.tokenType || 'Bearer')
}

export const clearAuthSession = (): void => {
    const session = getSessionStorage()
    const local = getLocalStorage()

    AUTH_KEYS.forEach((key: AuthKey) => {
        session?.removeItem(key)
        local?.removeItem(key)
    })
}

export const getAuthToken = (): string | null => {
    const session = getSessionStorage()
    return session?.getItem('authToken') || null
}

export const getUserId = (): string | null => {
    const session = getSessionStorage()
    return session?.getItem('userId') || null
}

