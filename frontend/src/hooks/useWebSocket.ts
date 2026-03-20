import { useEffect, useRef, useCallback } from 'react'
import { useChatStore } from '../stores/chatStore'
import type { Task } from '../stores/chatStore'
import { buildWebSocketUrl } from '../utils/api'
import { getAuthToken } from '../utils/auth'

interface WebSocketMessage {
    type: 'status' | 'plan' | 'task_update' | 'tool_call' | 'message' | 'message_chunk' | 'error'
    [key: string]: any
}

export function useWebSocket(userId: string | null, sessionId: string | null) {
    const wsRef = useRef<WebSocket | null>(null)
    const {
        setStatus,
        setCurrentTasks,
        updateCurrentTask,
        updateMessageTasks,
        clearCurrentState,
        addMessage,
        updateMessage,
        updateMessageReasoning,
        agentMode,
    } = useChatStore()
    const streamingMessageId = useRef<string | null>(null)
    const streamingContent = useRef<string>('')
    const currentTasksRef = useRef<Task[]>([])
    const planMessageId = useRef<string | null>(null)  // 用于存储计划消息的 ID

    // 建立连接
    const connect = useCallback(() => {
        if (!userId || !sessionId) return

        // WebSocket auth
        const token = getAuthToken()
        if (!token) return
        const wsUrl = buildWebSocketUrl(
            `/ws/chat/${userId}/${sessionId}?token=${encodeURIComponent(token)}`
        )

        const ws = new WebSocket(wsUrl)

        ws.onopen = () => {
            // WebSocket 已连接
        }

        ws.onmessage = (event) => {
            try {
                const data: WebSocketMessage = JSON.parse(event.data)
                handleMessage(data)
            } catch (e) {
                console.error('解析消息失败:', e)
            }
        }

        ws.onclose = (event) => {
            // WebSocket 已断开
            // 如果会话不存在，清空当前会话
            if (event.code === 1000 || event.reason.includes('session_not_found')) {
                // TODO: 通知用户会话不存在
            }
            // 尝试重连
            setTimeout(() => {
                if (wsRef.current === ws) {
                    connect()
                }
            }, 3000)
        }

        ws.onerror = (error) => {
            console.error('WebSocket 错误:', error)
        }

        wsRef.current = ws
    }, [sessionId, userId])

    // 处理消息
    const handleMessage = useCallback((data: WebSocketMessage) => {
        console.log('收到消息:', data.type)
        switch (data.type) {
            case 'status':
                console.log('状态更新:', data.status)
                setStatus(data.status)
                break

            case 'plan':
                console.log('收到计划:', data.tasks)
                const tasks = data.tasks.map((t: any) => ({
                    id: t.id,
                    description: t.description,
                    tool_name: t.tool_name,
                    status: t.status,
                    reasoning: t.reasoning || '',
                }))
                setCurrentTasks(tasks)
                currentTasksRef.current = tasks
                
                // 创建一条仅包含任务列表的消息（内容为空）
                const newPlanMessageId = Date.now().toString()
                planMessageId.current = newPlanMessageId
                addMessage({
                    id: newPlanMessageId,
                    role: 'assistant',
                    content: '',
                    timestamp: new Date().toISOString(),
                    tasks: [...tasks],
                })
                break

            case 'task_update':
                console.log('任务更新:', data.task_id, data.status)
                updateCurrentTask(data.task_id, {
                    status: data.status,
                    result: data.result,
                    reasoning: data.reasoning,
                })
                currentTasksRef.current = currentTasksRef.current.map(task =>
                    task.id === data.task_id
                        ? { ...task, status: data.status, result: data.result, reasoning: data.reasoning }
                        : task
                )
                // 同步更新计划消息中的任务列表
                if (planMessageId.current) {
                    updateMessageTasks(planMessageId.current, currentTasksRef.current)
                }
                break

            case 'message':
                clearCurrentState()
                if (data.replace_stream && streamingMessageId.current) {
                    updateMessage(streamingMessageId.current, data.content || '')
                    updateMessageReasoning(streamingMessageId.current, data.reasoning || '')
                    streamingContent.current = data.content || ''
                    streamingMessageId.current = null
                } else {
                    addMessage({
                        id: Date.now().toString(),
                        role: data.role,
                        content: data.content,
                        timestamp: data.timestamp || new Date().toISOString(),
                        reasoning: data.reasoning,
                    })
                    streamingMessageId.current = null
                }
                break

            case 'message_chunk':
                if (!streamingMessageId.current) {
                    // 使用计划消息的 ID，如果没有则创建新消息
                    const messageId = planMessageId.current || Date.now().toString()
                    streamingMessageId.current = messageId
                    streamingContent.current = data.content
                    
                    // 如果没有计划消息 ID，说明没有任务列表，直接新增消息
                    if (!planMessageId.current) {
                        addMessage({
                            id: messageId,
                            role: 'assistant',
                            content: data.content,
                            timestamp: new Date().toISOString(),
                        })
                    } else {
                        // 更新计划消息内容
                        updateMessage(messageId, data.content)
                    }
                } else {
                    streamingContent.current += data.content
                    updateMessage(streamingMessageId.current, streamingContent.current)
                }
                break

            case 'error':
                console.error('Agent 错误:', data.message)
                setStatus('error')
                streamingMessageId.current = null
                break
        }
    }, [
        setStatus,
        setCurrentTasks,
        updateCurrentTask,
        updateMessageTasks,
        clearCurrentState,
        addMessage,
        updateMessage,
        updateMessageReasoning,
        agentMode,
    ])

    // 发送消息
    const sendMessage = useCallback((content: string) => {
        if (wsRef.current?.readyState === WebSocket.OPEN) {
            // 重置流式消息 ID，确保新消息创建新的回复
            streamingMessageId.current = null
            streamingContent.current = ''
            currentTasksRef.current = []
            planMessageId.current = null
            clearCurrentState()
            
            wsRef.current.send(JSON.stringify({
                type: 'message',
                content,
                agent_mode: agentMode,
            }))

            // 添加用户消息到本地
            addMessage({
                id: Date.now().toString(),
                role: 'user',
                content,
                timestamp: new Date().toISOString(),
            })
        }
    }, [addMessage, agentMode, clearCurrentState])

    // 取消执行
    const cancel = useCallback(() => {
        if (wsRef.current?.readyState === WebSocket.OPEN) {
            wsRef.current.send(JSON.stringify({ type: 'cancel' }))
        }
    }, [])

    // 连接管理
    useEffect(() => {
        connect()

        return () => {
            wsRef.current?.close()
            wsRef.current = null
        }
    }, [connect])

    return {
        sendMessage,
        cancel,
        isConnected: wsRef.current?.readyState === WebSocket.OPEN,
    }
}


