"""Dukaan Kavach AI calling agent (ported from Paytm-Mohalla's OpenLine stack).

A helper around the product, never part of getting paid. The hosted API only queues rows in `calls`;
the worker on the venue laptop (python -m app.calling) claims them, dials through the OpenLine SIM gateway,
and runs the voice conversation (VAD -> Groq Whisper -> LLM -> edge-tts) on ws://127.0.0.1:9101/agent.
"""
