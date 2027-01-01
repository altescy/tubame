from .main import main

try:
    main()
except KeyboardInterrupt:
    raise SystemExit(130) from None
