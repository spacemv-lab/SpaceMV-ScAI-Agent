import { create } from 'zustand'
import { buildApiUrl } from '../utils/api'
import { clearAuthSession, getAuthToken } from '../utils/auth'

export interface Message {
    id: string
    role: 'user' | 'assistant'
    content: string
    timestamp: string
    reasoning?: string
    tasks?: Task[]
    tool_calls?: ToolCall[]
}

export interface Task {
    id: string
    description: string
    tool_name?: string
    status: 'pending' | 'running' | 'success' | 'failed'
    result?: string
    reasoning?: string
    duration_ms?: number
}

export interface ToolCall {
    id: string
    tool_name: string
    status: 'running' | 'completed' | 'error'
    duration_ms?: number
    result?: string
}

export interface Session {
    id: string
    title: string
    created_at: string
    updated_at: string
    message_count: number
}

interface ChatState {
    // User
    userId: string | null

    // Session management
    sessions: Session[]
    currentSessionId: string | null

    // Agent mode
    agentMode: boolean

    // Messages
    messages: Message[]

    // Agent status
    status: 'idle' | 'planning' | 'executing' | 'answering' | 'reflecting' | 'summarizing' | 'completed' | 'error'

    // Current executing tasks (for real-time display)
    currentTasks: Task[]

    // Actions
    setUserId: (userId: string | null) => void
    setSessions: (sessions: Session[]) => void
    setCurrentSession: (sessionId: string | null) => void
    addSession: (session: Session) => void
    deleteSession: (sessionId: string) => void
    updateSession: (sessionId: string, updates: Partial<Session>) => void

    addMessage: (message: Message) => void
    updateMessage: (messageId: string, content: string) => void
    updateMessageReasoning: (messageId: string, reasoning: string) => void
    setMessages: (messages: Message[]) => void

    setStatus: (status: ChatState['status']) => void
    setCurrentTasks: (tasks: Task[]) => void
    updateCurrentTask: (taskId: string, updates: Partial<Task>) => void
    updateMessageTasks: (messageId: string, tasks: Task[]) => void
    clearCurrentState: () => void

    setAgentMode: (agentMode: boolean) => void

    reset: () => void
}

export const useChatStore = create<ChatState>((set) => ({
    userId: null,
    sessions: [],
    currentSessionId: null,
    agentMode: false,
    messages: [],
    status: 'idle',
    currentTasks: [],

    setUserId: (userId) => set({ userId }),

    setSessions: (sessions) => set({ sessions: Array.isArray(sessions) ? sessions : [] }),

    setCurrentSession: async (sessionId) => {
        const state = useChatStore.getState()
        set({
            currentSessionId: sessionId,
            messages: [],
            currentTasks: [],
            status: 'idle',
        })

        if (!sessionId) {
            return
        }
        
        // 从后端加载会话历史
        try {
            const userId = state.userId
            if (userId) {
                const token = getAuthToken()
                const headers: HeadersInit = token ? { Authorization: `Bearer ${token}` } : {}
                const res = await fetch(buildApiUrl(`/api/sessions/${sessionId}?user_id=${userId}`), { headers })
                if (!res.ok) {
                    if (res.status === 401) {
                        clearAuthSession()
                        set({
                            userId: null,
                            currentSessionId: null,
                            messages: [],
                            currentTasks: [],
                            status: 'idle',
                        })
                    }
                    return
                }
                const data = await res.json()
                if (data.messages) {
                    set({ messages: data.messages })
                }
            }
        } catch (error) {
            console.error('加载会话历史失败:', error)
        }
    },

    addSession: (session) => set((state) => ({
        sessions: [session, ...state.sessions],
    })),

    deleteSession: (sessionId) => set((state) => ({
        sessions: state.sessions.filter((s) => s.id !== sessionId),
        currentSessionId: state.currentSessionId === sessionId ? null : state.currentSessionId,
        messages: state.currentSessionId === sessionId ? [] : state.messages,
    })),

    updateSession: (sessionId, updates) => set((state) => ({
        sessions: state.sessions.map((s) =>
            s.id === sessionId ? { ...s, ...updates } : s
        ),
    })),

    addMessage: (message) => set((state) => ({
        messages: [...state.messages, message],
    })),

    updateMessage: (messageId, content) => set((state) => ({
        messages: state.messages.map((msg) =>
            msg.id === messageId ? { ...msg, content } : msg
        ),
    })),

    updateMessageReasoning: (messageId, reasoning) => set((state) => ({
        messages: state.messages.map((msg) =>
            msg.id === messageId ? { ...msg, reasoning } : msg
        ),
    })),

    setMessages: (messages) => set({ messages }),

    setStatus: (status) => set({ status }),

    setCurrentTasks: (tasks) => set({ currentTasks: tasks }),

    updateCurrentTask: (taskId, updates) => set((state) => ({
        currentTasks: state.currentTasks.map((task) =>
            task.id === taskId ? { ...task, ...updates } : task
        ),
    })),

    updateMessageTasks: (messageId, tasks) => set((state) => ({
        messages: state.messages.map((msg) =>
            msg.id === messageId
                ? { ...msg, tasks: [...tasks] }
                : msg
        ),
    })),

    clearCurrentState: () => set({
        currentTasks: [],
    }),

    setAgentMode: (agentMode) => set({ agentMode }),

    reset: () => set({
        sessions: [],
        currentSessionId: null,
        messages: [],
        currentTasks: [],
        status: 'idle',
    }),
}))

