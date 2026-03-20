import { useRef, useState, useEffect } from 'react'
import {
    Bot, Sparkles, ChevronDown, Settings, Share,
    Paperclip, Image, Globe, Send,
    CheckCircle2, Loader2, AlertCircle, Clock, SlidersHorizontal
} from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import { useChatStore, Message, Task } from '../stores/chatStore'
import { useWebSocket } from '../hooks/useWebSocket'
import { buildApiUrl } from '../utils/api'
import { getAuthToken } from '../utils/auth'

interface ChatAreaProps {
    userId: string | null
    sessionId: string | null
}

const markdownUrlTransform = (url: string) => {
    const normalized = url.trim().toLowerCase()
    if (normalized.startsWith('data:image/')) {
        return url
    }
    return url
}

export function ChatArea({ userId, sessionId }: ChatAreaProps) {
    const { messages, status, agentMode } = useChatStore()
    const { sendMessage } = useWebSocket(userId, sessionId)
    const [inputValue, setInputValue] = useState('')
    const [showModelSelector, setShowModelSelector] = useState(false)
    const [showSettings, setShowSettings] = useState(false)
    const [modelConfig, setModelConfig] = useState<any>(null)
    const [currentProvider, setCurrentProvider] = useState('')
    const [currentModel, setCurrentModel] = useState('')
    const [loadingModels, setLoadingModels] = useState(true)
    const [llmParams, setLLMParams] = useState({
        temperature: 0.3,
        maxTokens: 10000,
        topP: 0.9,
        topK: 40,
    })

    const messagesEndRef = useRef<HTMLDivElement>(null)

    const getAuthHeaders = (): HeadersInit => {
        const token = getAuthToken()
        return token ? { Authorization: `Bearer ${token}` } : {}
    }

    useEffect(() => {
        fetchLLMParams()
    }, [])

    // 加载模型配置
    useEffect(() => {
        const loadModels = async () => {
            try {
                const response = await fetch(buildApiUrl('/api/llm/models'), {
                    headers: getAuthHeaders(),
                })
                const data = await response.json()
                setModelConfig(data)
                setCurrentProvider(data.current?.provider || '')
                setCurrentModel(data.current?.model || '')
            } catch (error) {
                console.error('加载模型配置失败:', error)
            } finally {
                setLoadingModels(false)
            }
        }
        loadModels()
    }, [])

    // 切换模型
    const switchModel = async (provider: string, model: string) => {
        try {
            const response = await fetch(buildApiUrl('/api/llm/config'), {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                body: JSON.stringify({ provider, model }),
            })
            const result = await response.json()
            if (result.success) {
                setCurrentProvider(provider)
                setCurrentModel(model)
                setShowModelSelector(false)
                console.log('模型切换成功:', result)
            } else {
                console.error('模型切换失败:', result.error)
            }
        } catch (error) {
            console.error('模型切换出错:', error)
        }
    }

    // 获取 LLM 参数
    const fetchLLMParams = async () => {
        try {
            const response = await fetch(buildApiUrl('/api/llm/params'), {
                headers: getAuthHeaders(),
            })
            const result = await response.json()
            if (result.params) {
                setLLMParams({
                    temperature: result.params.temperature,
                    maxTokens: result.params.max_tokens,
                    topP: result.params.top_p,
                    topK: result.params.top_k,
                })
            }
        } catch (error) {
            console.error('获取 LLM 参数失败:', error)
        }
    }

    // 保存 LLM 参数
    const saveLLMParams = async () => {
        try {
            const response = await fetch(buildApiUrl('/api/llm/params'), {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
                body: JSON.stringify({
                    temperature: llmParams.temperature,
                    max_tokens: llmParams.maxTokens,
                    top_p: llmParams.topP,
                    top_k: llmParams.topK,
                }),
            })
            const result = await response.json()
            if (result.success) {
                console.log('参数保存成功:', result.params)
                setShowSettings(false)
            } else {
                console.error('参数保存失败:', result.error)
            }
        } catch (error) {
            console.error('参数保存出错:', error)
        }
    }

    // 自动滚动到底部
    useEffect(() => {
        messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
    }, [messages])

    // 发送消息
    const handleSend = () => {
        if (inputValue.trim() && sessionId) {
            sendMessage(inputValue.trim())
            setInputValue('')
        }
    }

    // 键盘事件
    const handleKeyDown = (e: React.KeyboardEvent) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault()
            handleSend()
        }
    }

    // 获取状态文案
    const getStatusText = () => {
        switch (status) {
            case 'planning': return '正在规划任务...'
            case 'executing': return '正在执行...'
            case 'answering': return '正在回答...'
            case 'reflecting': return '正在反思...'
            case 'summarizing': return '正在总结...'
            case 'completed': return agentMode ? 'Agent 正在待命' : 'LLM 正在待命'
            case 'error': return '执行出错'
            default: return agentMode ? 'Agent 正在待命' : 'LLM 正在待命'
        }
    }

    return (
        <main className={`chat-area ${showSettings ? 'has-settings-open' : ''}`}>
            {/* Header */}
            <header className="chat-header">
                <div className="chat-header-left">
                    <div 
                        className="model-selector"
                        style={{ cursor: 'pointer', position: 'relative' }}
                        onClick={() => setShowModelSelector(!showModelSelector)}
                    >
                        <Sparkles size={14} style={{ color: 'var(--color-blue-600)' }} />
                        <span style={{ fontSize: '0.875rem', fontWeight: 600 }}>
                            {loadingModels ? '加载中...' : (currentModel || '未配置模型')}
                        </span>
                        <ChevronDown size={14} style={{ color: 'var(--color-slate-400)' }} />
                        
                        {showModelSelector && modelConfig && (
                            <div style={{
                                position: 'absolute',
                                top: '100%',
                                left: 0,
                                marginTop: '0.5rem',
                                background: 'white',
                                border: '1px solid var(--color-slate-200)',
                                borderRadius: '0.5rem',
                                boxShadow: '0 10px 15px -3px rgba(0, 0, 0, 0.1)',
                                zIndex: 1000,
                                minWidth: '280px',
                                maxHeight: '400px',
                                overflowY: 'auto',
                            }}>
                                {Array.isArray(modelConfig.providers) && modelConfig.providers.length > 0 ? modelConfig.providers.map((provider: any) => (
                                    <div key={provider.id}>
                                        <div style={{
                                            padding: '0.5rem 0.75rem',
                                            fontSize: '0.75rem',
                                            fontWeight: 600,
                                            color: 'var(--color-slate-500)',
                                            background: 'var(--color-slate-50)',
                                            borderBottom: '1px solid var(--color-slate-100)',
                                            display: 'flex',
                                            alignItems: 'center',
                                            gap: '0.5rem',
                                        }}>
                                            <span>{provider.icon}</span>
                                            <span>{provider.name}</span>
                                        </div>
                                        {provider.models.map((model: any) => (
                                            <div
                                                key={model.id}
                                                onClick={() => switchModel(provider.id, model.id)}
                                                style={{
                                                    padding: '0.625rem 0.875rem',
                                                    cursor: 'pointer',
                                                    fontSize: '0.875rem',
                                                    color: 'var(--color-slate-700)',
                                                    transition: 'all 0.15s',
                                                    display: 'flex',
                                                    alignItems: 'center',
                                                    gap: '0.5rem',
                                                }}
                                                onMouseEnter={(e) => {
                                                    e.currentTarget.style.background = 'var(--color-slate-50)'
                                                }}
                                                onMouseLeave={(e) => {
                                                    e.currentTarget.style.background = 'transparent'
                                                }}
                                            >
                                                {currentProvider === provider.id && currentModel === model.id && (
                                                    <CheckCircle2 size={14} style={{ color: 'var(--color-blue-600)' }} />
                                                )}
                                                <span style={{ marginLeft: currentProvider === provider.id && currentModel === model.id ? '0' : '1.25rem' }}>
                                                    {model.display_name}
                                                </span>
                                            </div>
                                        ))}
                                    </div>
                                )) : (
                                    <div style={{
                                        padding: '0.875rem',
                                        fontSize: '0.8125rem',
                                        color: 'var(--color-slate-500)',
                                        lineHeight: 1.5,
                                    }}>
                                        未获取到可用模型，请检查 API 地址和后端 `.env` 中的 `LLM_MODELS_*` 配置。
                                    </div>
                                )}
                            </div>
                        )}
                    </div>
                    <div style={{ height: '16px', width: '1px', background: 'var(--color-slate-200)' }} />
                    <div className="status-indicator">
                        <div className={`status-dot ${status === 'error' ? 'status-failed' : ''}`}
                            style={{ background: status === 'idle' || status === 'completed' ? 'var(--color-green-500)' : 'var(--color-blue-500)' }} />
                        <span className="status-text">{getStatusText()}</span>
                    </div>
                    <div style={{ 
                        padding: '0.25rem 0.5rem', 
                        borderRadius: '0.25rem', 
                        fontSize: '0.75rem', 
                        fontWeight: 500,
                        color: agentMode ? 'var(--color-blue-600)' : 'var(--color-slate-600)',
                        backgroundColor: agentMode ? 'var(--color-blue-50)' : 'var(--color-slate-100)',
                        border: agentMode ? '1px solid var(--color-blue-200)' : '1px solid var(--color-slate-200)'
                    }}>
                        {agentMode ? 'Agent 模式' : 'LLM 模式'}
                    </div>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                    <button 
                        className="btn btn-secondary"
                        onClick={() => setShowSettings(!showSettings)}
                    >
                        <SlidersHorizontal size={14} />
                        <span>参数设置</span>
                    </button>
                    <button className="btn btn-ghost">
                        <Share size={18} />
                    </button>
                </div>
            </header>

            {/* 参数设置面板 */}
            {showSettings && (
                <div className="settings-panel">
                    <div className="settings-header">
                        <h3>模型参数设置</h3>
                        <button 
                            className="btn btn-ghost"
                            onClick={() => setShowSettings(false)}
                        >
                            <ChevronDown size={16} />
                        </button>
                    </div>
                    <div className="settings-content">
                        <div className="setting-item">
                            <label>
                                <span>Temperature (温度)</span>
                                <span className="setting-value">{llmParams.temperature}</span>
                            </label>
                            <div className="setting-input-group">
                                <input
                                    type="range"
                                    min="0"
                                    max="2"
                                    step="0.1"
                                    value={llmParams.temperature}
                                    onChange={(e) => setLLMParams({ ...llmParams, temperature: parseFloat(e.target.value) })}
                                    className="setting-slider"
                                />
                                <input
                                    type="number"
                                    min="0"
                                    max="2"
                                    step="0.1"
                                    value={llmParams.temperature}
                                    onChange={(e) => setLLMParams({ ...llmParams, temperature: parseFloat(e.target.value) || 0 })}
                                    className="setting-number-input"
                                />
                            </div>
                            <p className="setting-description">
                                控制输出的随机性。值越高，输出越随机；值越低，输出越确定。
                            </p>
                        </div>

                        <div className="setting-item">
                            <label>
                                <span>Max Tokens (最大令牌数)</span>
                                <span className="setting-value">{llmParams.maxTokens}</span>
                            </label>
                            <div className="setting-input-group">
                                <input
                                    type="range"
                                    min="100"
                                    max="20000"
                                    step="100"
                                    value={llmParams.maxTokens}
                                    onChange={(e) => setLLMParams({ ...llmParams, maxTokens: parseInt(e.target.value) || 100 })}
                                    className="setting-slider"
                                />
                                <input
                                    type="number"
                                    min="1"
                                    step="1"
                                    value={llmParams.maxTokens}
                                    onChange={(e) => setLLMParams({ ...llmParams, maxTokens: parseInt(e.target.value) || 100 })}
                                    className="setting-number-input"
                                />
                            </div>
                            <p className="setting-description">
                                控制模型输出的最大长度。值越大，输出越长。
                            </p>
                        </div>

                        <div className="setting-item">
                            <label>
                                <span>Top P (核采样)</span>
                                <span className="setting-value">{llmParams.topP}</span>
                            </label>
                            <div className="setting-input-group">
                                <input
                                    type="range"
                                    min="0"
                                    max="1"
                                    step="0.05"
                                    value={llmParams.topP}
                                    onChange={(e) => setLLMParams({ ...llmParams, topP: parseFloat(e.target.value) })}
                                    className="setting-slider"
                                />
                                <input
                                    type="number"
                                    min="0"
                                    max="1"
                                    step="0.05"
                                    value={llmParams.topP}
                                    onChange={(e) => setLLMParams({ ...llmParams, topP: parseFloat(e.target.value) || 0 })}
                                    className="setting-number-input"
                                />
                            </div>
                            <p className="setting-description">
                                控制从概率最高的词元中采样的比例。值越小，输出越集中。
                            </p>
                        </div>

                        <div className="setting-item">
                            <label>
                                <span>Top K (Top-K 采样)</span>
                                <span className="setting-value">{llmParams.topK}</span>
                            </label>
                            <div className="setting-input-group">
                                <input
                                    type="range"
                                    min="1"
                                    max="100"
                                    step="1"
                                    value={llmParams.topK}
                                    onChange={(e) => setLLMParams({ ...llmParams, topK: parseInt(e.target.value) || 1 })}
                                    className="setting-slider"
                                />
                                <input
                                    type="number"
                                    min="1"
                                    step="1"
                                    value={llmParams.topK}
                                    onChange={(e) => setLLMParams({ ...llmParams, topK: parseInt(e.target.value) || 1 })}
                                    className="setting-number-input"
                                />
                            </div>
                            <p className="setting-description">
                                从概率最高的 K 个词元中采样。值越小，输出越保守。
                            </p>
                        </div>

                        <div className="setting-actions">
                            <button 
                                className="btn btn-primary"
                                onClick={saveLLMParams}
                            >
                                保存设置
                            </button>
                            <button 
                                className="btn btn-secondary"
                                onClick={() => setLLMParams({
                                    temperature: 0.3,
                                    maxTokens: 10000,
                                    topP: 0.9,
                                    topK: 40,
                                })}
                            >
                                重置默认
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {/* Messages */}
            <div className="chat-messages hide-scrollbar">
                {!sessionId ? (
                    <div style={{
                        display: 'flex',
                        flexDirection: 'column',
                        alignItems: 'center',
                        justifyContent: 'center',
                        height: '100%',
                        color: 'var(--color-slate-400)',
                    }}>
                        <Bot size={48} style={{ marginBottom: '1rem', opacity: 0.5 }} />
                        <p>选择或创建一个会话开始对话</p>
                    </div>
                ) : (
                    <>
                        {messages.map((msg) => (
                            <MessageBubble key={msg.id} message={msg} />
                        ))}

                        <div ref={messagesEndRef} />
                    </>
                )}
            </div>

            {/* Input */}
            <footer className="chat-input-container">
                <div className="chat-input-inner">
                    {/* Input Box */}
                    <div className="input-box">
                        <textarea
                            className="input-textarea"
                            placeholder="输入指令，Shift+Enter 换行..."
                            value={inputValue}
                            onChange={(e) => setInputValue(e.target.value)}
                            onKeyDown={handleKeyDown}
                            disabled={!sessionId}
                        />
                        <div className="input-toolbar">
                            <div className="toolbar-left">
                                <button className="toolbar-btn"><Paperclip size={18} /></button>
                                <button className="toolbar-btn"><Image size={18} /></button>
                                <button className="toolbar-btn"><Globe size={18} /></button>
                            </div>
                            <button
                                className="send-btn"
                                onClick={handleSend}
                                disabled={!inputValue.trim() || !sessionId}
                            >
                                <span>发送</span>
                                <Send size={14} />
                            </button>
                        </div>
                    </div>

                    <p className="chat-disclaimer">
                        Agent 可能会产生偏差，请核实重要信息。
                    </p>
                </div>
            </footer>
        </main>
    )
}

// 消息气泡组件
function MessageBubble({ message }: { message: Message }) {
    const isUser = message.role === 'user'
    const time = new Date(message.timestamp).toLocaleTimeString('zh-CN', {
        hour: '2-digit',
        minute: '2-digit'
    })

    return (
        <div className={`message ${isUser ? 'message-user' : 'message-assistant'}`}>
            <div className="message-content-wrapper">
                {!isUser && (
                    <div className="assistant-header">
                        <div className="assistant-avatar">
                            <Bot size={16} />
                        </div>
                        <span className="assistant-name">AI Assistant</span>
                    </div>
                )}

                {/* 如果有任务列表，显示任务列表 */}
                {!isUser && message.tasks && message.tasks.length > 0 && (
                    <TaskList tasks={message.tasks} />
                )}

                {!isUser && (!message.tasks || message.tasks.length === 0) && typeof message.reasoning === 'string' && (
                    <ReasoningPanel
                        reasoning={message.reasoning}
                        emptyText="（本次回答未返回可展示的思考过程）"
                    />
                )}

                {/* 只有当消息内容不为空时才显示消息内容 */}
                {message.content && (
                    <div className="message-content">
                        <ReactMarkdown urlTransform={markdownUrlTransform}>{message.content}</ReactMarkdown>
                    </div>
                )}

                <div className="message-time">{time}</div>
            </div>
        </div>
    )
}

function ReasoningPanel({
    reasoning,
    emptyText,
}: {
    reasoning: string
    emptyText: string
}) {
    const [expanded, setExpanded] = useState(false)
    const reasoningText = (reasoning || '').trim()

    return (
        <div className="reasoning-panel">
            <button
                type="button"
                className="reasoning-toggle"
                onClick={() => setExpanded((prev) => !prev)}
            >
                <ChevronDown
                    size={14}
                    style={{
                        transform: expanded ? 'rotate(0deg)' : 'rotate(-90deg)',
                        transition: 'transform 0.2s',
                    }}
                />
                <span>思考过程</span>
            </button>
            {expanded && (
                <div className="reasoning-content">
                    {reasoningText ? (
                        <ReactMarkdown urlTransform={markdownUrlTransform}>{reasoningText}</ReactMarkdown>
                    ) : (
                        <span className="reasoning-empty">{emptyText}</span>
                    )}
                </div>
            )}
        </div>
    )
}

// 任务列表组件
function TaskList({ tasks }: { tasks: Task[] }) {
    const [expandedReasoning, setExpandedReasoning] = useState<Record<string, boolean>>({})

    const getStatusIcon = (status: string) => {
        switch (status) {
            case 'pending':
                return <Clock size={14} className="status-pending" />
            case 'running':
                return <Loader2 size={14} className="spinner status-running" />
            case 'success':
                return <CheckCircle2 size={14} className="status-success" />
            case 'failed':
                return <AlertCircle size={14} className="status-failed" />
            default:
                return <Clock size={14} className="status-pending" />
        }
    }

    const getStatusText = (status: string) => {
        switch (status) {
            case 'pending':
                return '待执行'
            case 'running':
                return '执行中'
            case 'success':
                return '已完成'
            case 'failed':
                return '失败'
            default:
                return '待执行'
        }
    }

    return (
        <div className="task-panel">
            <div className="task-panel-header">
                <Settings size={12} />
                <span>执行计划</span>
            </div>
            <div className="task-list">
                {tasks.map((task, index) => {
                    // 从任务 ID 中提取序号
                    const taskNumber = task.id.match(/step_(\d+)/)?.[1] || (index + 1).toString()
                    const taskReasoning = (task.reasoning || '').trim()
                    const taskExpanded = !!expandedReasoning[task.id]
                    return (
                        <div key={task.id} className="task-item">
                            <div className="task-item-main">
                                <div className="task-item-left">
                                    <div className="task-item-number">
                                        {taskNumber}.
                                    </div>
                                    <div className="task-item-status">
                                        {getStatusIcon(task.status)}
                                    </div>
                                    <div className="task-item-content">
                                        <span className="task-item-text">
                                            {task.description}
                                        </span>
                                        {task.tool_name && (
                                            <span className="task-item-tool">
                                                工具: {task.tool_name}
                                            </span>
                                        )}
                                    </div>
                                </div>
                                <div className="task-item-right">
                                    <span className="task-item-status-text">
                                        {getStatusText(task.status)}
                                    </span>
                                </div>
                            </div>
                            <div className="task-reasoning-panel">
                                <button
                                    type="button"
                                    className="task-reasoning-toggle"
                                    onClick={() =>
                                        setExpandedReasoning((prev) => ({
                                            ...prev,
                                            [task.id]: !prev[task.id],
                                        }))
                                    }
                                >
                                    <ChevronDown
                                        size={12}
                                        style={{
                                            transform: taskExpanded ? 'rotate(0deg)' : 'rotate(-90deg)',
                                            transition: 'transform 0.2s',
                                        }}
                                    />
                                    <span>思考过程</span>
                                </button>
                                {taskExpanded && (
                                    <div className="task-reasoning-content">
                                        {taskReasoning ? (
                                            <ReactMarkdown urlTransform={markdownUrlTransform}>{taskReasoning}</ReactMarkdown>
                                        ) : (
                                            <span className="reasoning-empty">（本步骤未返回可展示的思考过程）</span>
                                        )}
                                    </div>
                                )}
                            </div>
                        </div>
                    )
                })}
            </div>
        </div>
    )
}

