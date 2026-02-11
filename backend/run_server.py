import uvicorn
import sys
import os

if __name__ == "__main__":
    try:
        print("Starting uvicorn programmatically...")
        # Add backend to sys.path
        sys.path.append(os.getcwd())
        
        uvicorn.run(
            "main:app",
            host="0.0.0.0",
            port=8000,
            reload=True,
            log_level="debug"
        )
    except Exception as e:
        print(f"FAILED to start uvicorn: {e}")
        import traceback
        traceback.print_exc()
