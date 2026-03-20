import { MessageSquare, MoreHorizontal, PenSquare, ToggleLeft, ToggleRight } from 'lucide-react'
import { useChatStore, Session } from '../stores/chatStore'
import { useEffect, useState, useRef } from 'react'
import logo from '../assets/logo.png'
import { buildApiUrl } from '../utils/api'
import { clearAuthSession, getAuthToken } from '../utils/auth'

interface SidebarProps {
    userId: string | null
}

export function Sidebar({ userId }: SidebarProps) {
    const { sessions, currentSessionId, setCurrentSession, setSessions, agentMode, setAgentMode } = useChatStore()

    const getAuthHeaders = (): HeadersInit => {
        const token = getAuthToken()
        return token ? { Authorization: `Bearer ${token}` } : {}
    }

    const clearAuthAndReload = () => {
        clearAuthSession()
        window.location.reload()
    }

    const fetchSessions = async (uid: string) => {
        const res = await fetch(buildApiUrl(`/api/sessions?user_id=${uid}`), {
            headers: getAuthHeaders(),
        })

        if (res.status === 401) {
            clearAuthAndReload()
            return []
        }

        if (!res.ok) {
            throw new Error(`加载会话失败: ${res.status}`)
        }

        const data = await res.json()
        return Array.isArray(data) ? data : []
    }

    // 加载会话列表
    useEffect(() => {
        const loadSessions = async () => {
            if (!userId) return
            try {
                const data = await fetchSessions(userId)
                setSessions(data)
            } catch (error) {
                console.error('加载会话列表失败:', error)
                setSessions([])
            }
        }
        loadSessions()
    }, [userId]) // 当 userId 变化时重新加载会话列表
    // 创建新会话
    const handleNewSession = async () => {
        if (!userId) return
        try {
            const res = await fetch(buildApiUrl(`/api/sessions?user_id=${userId}`), {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    ...getAuthHeaders(),
                },
                body: JSON.stringify({}),
            })
            if (res.status === 401) {
                clearAuthAndReload()
                return
            }
            if (!res.ok) {
                throw new Error(`创建会话失败: ${res.status}`)
            }
            const session = await res.json()
            
            // 重新加载会话列表以确保与数据库一致
            const sessionsData = await fetchSessions(userId)
            setSessions(sessionsData)
            
            setCurrentSession(session.id)
        } catch (error) {
            console.error('创建会话失败:', error)
        }
    }

    // 删除会话
    const handleDeleteSession = async (sessionId: string) => {
        if (!confirm('确定要删除这个会话吗？')) {
            return
        }
        if (!userId) return
        try {
            await fetch(buildApiUrl(`/api/sessions/${sessionId}?user_id=${userId}`), {
                method: 'DELETE',
                headers: getAuthHeaders(),
            })
            
            // 重新加载会话列表以确保与数据库一致
            const sessionsData = await fetchSessions(userId)
            setSessions(sessionsData)
            
            // 如果删除的是当前会话，清空消息
            if (currentSessionId === sessionId) {
                setCurrentSession(null)
            }
        } catch (error) {
            console.error('删除会话失败:', error)
        }
    }

    // 修改会话名称
    const handleRenameSession = async (sessionId: string, currentTitle: string) => {
        if (!userId) return
        const newTitle = prompt('请输入新的会话名称：', currentTitle)
        if (newTitle && newTitle !== currentTitle) {
            try {
                const res = await fetch(buildApiUrl(`/api/sessions/${sessionId}?user_id=${userId}`), {
                    method: 'PUT',
                    headers: {
                        'Content-Type': 'application/json',
                        ...getAuthHeaders(),
                    },
                    body: JSON.stringify({ title: newTitle }),
                })
                if (res.status === 401) {
                    clearAuthAndReload()
                    return
                }
                
                if (!res.ok) {
                    throw new Error(`修改会话名称失败: ${res.status}`)
                }
                
                // 重新加载会话列表以确保与数据库一致
                const sessionsData = await fetchSessions(userId)
                setSessions(sessionsData)
            } catch (error) {
                console.error('修改会话名称失败:', error)
                alert('修改会话名称失败，请重试')
            }
        }
    }

    return (
        <aside className="sidebar">
            {/* Header */}
            <div className="sidebar-header">
                <div className="sidebar-logo">
                    <img src={logo} alt="ScAI Agent" className="sidebar-logo-icon" />
                    <span className="sidebar-title">ScAI Agent</span>
                </div>
                <button className="btn btn-ghost" onClick={handleNewSession} title="新建会话">
                    <PenSquare size={18} />
                </button>
            </div>

            {/* Session List */}
            <div className="sidebar-content hide-scrollbar">
                <div className="sidebar-section-title">最近会话</div>

                {(!Array.isArray(sessions) || sessions.length === 0) ? (
                    <div style={{ padding: '1rem', color: 'var(--color-slate-400)', fontSize: '0.875rem', textAlign: 'center' }}>
                        暂无会话，点击右上角新建
                    </div>
                ) : (
                    sessions.map((session) => (
                        <SessionItem
                            key={session.id}
                            session={session}
                            isActive={session.id === currentSessionId}
                            onClick={() => setCurrentSession(session.id)}
                            onDelete={() => handleDeleteSession(session.id)}
                            onRename={() => handleRenameSession(session.id, session.title)}
                        />
                    ))
                )}
            </div>

            {/* Footer */}
            <div className="sidebar-footer">
                <button 
                    className="btn btn-ghost" 
                    onClick={() => setAgentMode(!agentMode)}
                    style={{ 
                        width: '100%', 
                        justifyContent: 'flex-start',
                        gap: '0.5rem',
                        padding: '0.5rem 0.75rem',
                        borderRadius: '0.375rem',
                        fontSize: '0.875rem',
                        fontWeight: '500',
                        color: agentMode ? 'var(--color-blue-600)' : 'var(--color-slate-600)',
                        backgroundColor: agentMode ? 'var(--color-blue-50)' : 'transparent',
                        border: agentMode ? '1px solid var(--color-blue-200)' : '1px solid transparent',
                        marginBottom: '0.5rem'
                    }}
                >
                    {agentMode ? <ToggleRight size={18} /> : <ToggleLeft size={18} />}
                    <span>Agent 模式</span>
                </button>
            </div>
        </aside>
    )
}

interface SessionItemProps {
    session: Session
    isActive: boolean
    onClick: () => void
    onDelete?: () => void
    onRename?: () => void
}

function SessionItem({ session, isActive, onClick, onDelete, onRename }: SessionItemProps) {
    const [showMenu, setShowMenu] = useState(false)
    const menuRef = useRef<HTMLDivElement>(null)

    // 点击外部关闭菜单
    useEffect(() => {
        const handleClickOutside = (event: MouseEvent) => {
            if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
                setShowMenu(false)
            }
        }

        document.addEventListener('mousedown', handleClickOutside)
        return () => {
            document.removeEventListener('mousedown', handleClickOutside)
        }
    }, [])

    return (
        <div
            className={`session-item ${isActive ? 'active' : ''}`}
            onClick={onClick}
        >
            <MessageSquare size={16} style={{ opacity: 0.5, flexShrink: 0 }} />
            <span className="session-item-title">{session.title}</span>
            <div style={{ position: 'relative' }} ref={menuRef}>
                <button 
                    className="btn btn-ghost" 
                    style={{ padding: '4px', opacity: 0 }}
                    onClick={(e) => {
                        e.stopPropagation()
                        setShowMenu(!showMenu)
                    }}
                >
                    <MoreHorizontal size={14} />
                </button>
                {showMenu && (
                    <div className="session-menu">
                        <button 
                            className="session-menu-item"
                            onClick={(e) => {
                                e.stopPropagation()
                                onRename?.()
                                setShowMenu(false)
                            }}
                        >
                            <span>重命名</span>
                        </button>
                        <button 
                            className="session-menu-item session-menu-item-danger"
                            onClick={(e) => {
                                e.stopPropagation()
                                onDelete?.()
                                setShowMenu(false)
                            }}
                        >
                            <span>删除</span>
                        </button>
                    </div>
                )}
            </div>
        </div>
    )
}

