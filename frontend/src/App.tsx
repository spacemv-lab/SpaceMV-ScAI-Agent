import { useEffect, useRef, useState } from 'react'
import { Sidebar } from './components/Sidebar'
import { ChatArea } from './components/ChatArea'
import { Login } from './components/Login'
import { useChatStore } from './stores/chatStore'
import { buildApiUrl } from './utils/api'
import {
    bootstrapAuthFromLegacyLocalStorage,
    clearAuthSession,
    getAuthToken,
    getUserId,
    setAuthSession,
} from './utils/auth'

interface ScaiSsoPayload {
    id?: string
    name?: string
    email?: string
    authToken?: string
}

interface ScaiSsoResponse {
    code: number
    data?: {
        id: string
        name: string
        email: string
        token: string
        token_type: string
    }
}

const SSO_SOURCE = 'scai'
const SSO_SOURCE_KEY = 'source'
const SSO_PAYLOAD_KEY = 'scai_user'

function readUserIdFromStorage(): string | null {
    const token = getAuthToken()
    if (!token) {
        return null
    }

    return getUserId()
}

function clearAuthStorage(): void {
    clearAuthSession()
}

function parseScaiSsoPayload(): ScaiSsoPayload | null {
    const params = new URLSearchParams(window.location.search)
    if (params.get(SSO_SOURCE_KEY) !== SSO_SOURCE) {
        return null
    }

    const encodedPayload = params.get(SSO_PAYLOAD_KEY)
    if (!encodedPayload) {
        return null
    }

    try {
        return JSON.parse(decodeURIComponent(encodedPayload)) as ScaiSsoPayload
    } catch (error) {
        console.error('Failed to parse ScAI SSO payload:', error)
        return null
    }
}

function stripSsoQueryParams(): void {
    const currentUrl = new URL(window.location.href)
    currentUrl.searchParams.delete(SSO_SOURCE_KEY)
    currentUrl.searchParams.delete(SSO_PAYLOAD_KEY)
    window.history.replaceState({}, document.title, `${currentUrl.pathname}${currentUrl.search}${currentUrl.hash}`)
}

async function loginByScaiSso(payload: ScaiSsoPayload): Promise<string | null> {
    const name = (payload.name || payload.email || '').trim()
    if (!name) {
        return null
    }

    const response = await fetch(buildApiUrl('/api/auth/scai-sso-login'), {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify({
            user_id: payload.id,
            name,
            email: (payload.email || '').trim(),
            auth_token: payload.authToken || '',
        }),
    })

    if (!response.ok) {
        return null
    }

    const result = await response.json() as ScaiSsoResponse
    if (result.code !== 200 || !result.data?.id || !result.data?.token) {
        return null
    }

    setAuthSession({
        userId: result.data.id,
        userName: result.data.name,
        userEmail: result.data.email || '',
        authToken: result.data.token,
        tokenType: result.data.token_type || 'Bearer',
    })

    return result.data.id
}

function App() {
    const { currentSessionId, reset, setUserId: setStoreUserId } = useChatStore()
    const [userId, setUserId] = useState<string | null>(() => readUserIdFromStorage())
    const [showLogin, setShowLogin] = useState(false)
    const [isAuthBootstrapping, setIsAuthBootstrapping] = useState(true)
    const previousUserIdRef = useRef<string | null>(null)

    useEffect(() => {
        let cancelled = false

        const bootstrapAuth = async () => {
            const ssoPayload = parseScaiSsoPayload()
            if (ssoPayload) {
                // Always honor incoming ScAI SSO payload to avoid stale Agent session reuse.
                clearAuthStorage()
                if (!cancelled) {
                    setUserId(null)
                    setStoreUserId(null)
                }

                try {
                    const ssoUserId = await loginByScaiSso(ssoPayload)
                    if (!cancelled && ssoUserId) {
                        setUserId(ssoUserId)
                        setStoreUserId(ssoUserId)
                    }
                } catch (error) {
                    console.error('ScAI SSO login failed:', error)
                    if (!cancelled) {
                        clearAuthStorage()
                        setUserId(null)
                        setStoreUserId(null)
                    }
                } finally {
                    stripSsoQueryParams()
                    if (!cancelled) {
                        setIsAuthBootstrapping(false)
                    }
                }
                return
            }

            bootstrapAuthFromLegacyLocalStorage()
            const storedUserId = readUserIdFromStorage()
            if (storedUserId) {
                if (!cancelled) {
                    setUserId(storedUserId)
                    setStoreUserId(storedUserId)
                    setIsAuthBootstrapping(false)
                }
                return
            }

            if (!cancelled) {
                setIsAuthBootstrapping(false)
            }
        }

        void bootstrapAuth()

        return () => {
            cancelled = true
        }
    }, [setStoreUserId])

    useEffect(() => {
        setShowLogin(!userId)
    }, [userId])

    useEffect(() => {
        if (previousUserIdRef.current !== userId) {
            reset()
            previousUserIdRef.current = userId
        }
        setStoreUserId(userId)
    }, [userId, reset, setStoreUserId])

    const handleLogin = (loggedInUserId: string, _userInfo: any) => {
        setUserId(loggedInUserId)
        setStoreUserId(loggedInUserId)
        setShowLogin(false)
    }

    const handleLogout = () => {
        clearAuthStorage()
        setUserId(null)
        setStoreUserId(null)
        setShowLogin(true)
        reset()
    }

    if (isAuthBootstrapping) {
        return <div className="app-container" />
    }

    return (
        <div className="app-container">
            {showLogin ? (
                <Login onLogin={handleLogin} />
            ) : (
                <>
                    <Sidebar userId={userId} />
                    <ChatArea userId={userId} sessionId={currentSessionId} />
                    {userId && (
                        <button
                            onClick={handleLogout}
                            className="logout-button"
                            title="退出"
                        >
                            退出
                        </button>
                    )}
                </>
            )}
        </div>
    )
}

export default App
