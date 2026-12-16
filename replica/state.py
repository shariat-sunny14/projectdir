"""Ei request ta ki replica login er? (middleware set kore, request shesh hole reset)"""
import contextvars

REPLICA_ACTIVE = contextvars.ContextVar('replica_active', default=False)
