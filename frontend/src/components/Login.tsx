import { useState } from 'react'
import { LogIn } from 'lucide-react'
import { buildApiUrl } from '../utils/api'
import { setAuthSession } from '../utils/auth'

interface LoginProps {
    onLogin: (userId: string, userInfo: any) => void
}

interface LoginResponse {
    code: number
    result: string
    msg: string
    detail?: string
    data?: {
        id: string
        name: string
        email: string
        status: number
        token: string
        token_type: string
    }
}

export function Login({ onLogin }: LoginProps) {
    const [userId, setUserId] = useState('')
    const [password, setPassword] = useState('')
    const [error, setError] = useState('')
    const [loading, setLoading] = useState(false)

    const handleLogin = async (e: React.FormEvent) => {
        e.preventDefault()

        if (!userId || !password) {
            setError('请输入用户名和密码')
            return
        }

        setLoading(true)
        setError('')

        try {
            const response = await fetch(buildApiUrl('/api/auth/login'), {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    name: userId,
                    password,
                }),
            })

            const data: LoginResponse = await response.json()

            if (response.ok && data.code === 200 && data.data) {
                setAuthSession({
                    userId: data.data.id,
                    userName: data.data.name,
                    userEmail: data.data.email,
                    authToken: data.data.token,
                    tokenType: data.data.token_type || 'Bearer',
                })
                onLogin(data.data.id, data.data)
            } else {
                setError(data.msg || data.detail || '登录失败，请检查用户名和密码')
            }
        } catch (err) {
            console.error('登录错误:', err)
            setError('登录失败，请检查网络连接')
        } finally {
            setLoading(false)
        }
    }

    return (
        <div className="login-container">
            <div className="login-card">
                <div className="login-header">
                    <LogIn className="login-icon" size={48} />
                    <h1>ScAI Agent</h1>
                    <p>登录到系统</p>
                </div>

                {error && (
                    <div className="error-message">
                        {error}
                    </div>
                )}

                <form onSubmit={handleLogin} className="login-form">
                    <div className="form-group">
                        <label htmlFor="userId">用户名</label>
                        <input
                            id="userId"
                            type="text"
                            value={userId}
                            onChange={(e) => setUserId(e.target.value)}
                            placeholder="请输入用户名"
                            required
                            disabled={loading}
                        />
                    </div>

                    <div className="form-group">
                        <label htmlFor="password">密码</label>
                        <input
                            id="password"
                            type="password"
                            value={password}
                            onChange={(e) => setPassword(e.target.value)}
                            placeholder="请输入密码"
                            required
                            disabled={loading}
                        />
                    </div>

                    <button
                        type="submit"
                        className="login-button"
                        disabled={loading}
                    >
                        {loading ? '登录中...' : '登录'}
                    </button>
                </form>
            </div>
        </div>
    )
}

