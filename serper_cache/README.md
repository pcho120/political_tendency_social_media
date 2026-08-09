Serper cache directory

This directory stores cached Serper JSON responses when SERPER_CACHE is enabled.
Files are named by sha1(query).json

Use evaluate_1000.py --replay to enable replay mode (avoid live Serper calls on cache miss).
