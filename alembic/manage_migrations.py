#!/usr/bin/env python3
"""
Migration management utility script for Zuvo Backend.

This script provides convenient commands for managing database migrations
using Alembic.
"""

import subprocess
import sys
from pathlib import Path


def run_command(command: list[str]) -> int:
    """Run a command and return the exit code."""
    print(f"Running: {' '.join(command)}")
    return subprocess.run(command).returncode


def main():
    if len(sys.argv) < 2:
        print("Usage: python manage_migrations.py <command>")
        print("\nAvailable commands:")
        print("  create <message>  - Create a new migration")
        print("  upgrade          - Apply all pending migrations")
        print("  downgrade        - Downgrade to previous migration")
        print("  current          - Show current migration")
        print("  history          - Show migration history")
        print("  heads            - Show current heads")
        return 1

    command = sys.argv[1]
    
    if command == "create":
        if len(sys.argv) < 3:
            print("Error: Please provide a migration message")
            print("Usage: python manage_migrations.py create 'your message here'")
            return 1
        message = " ".join(sys.argv[2:])
        return run_command(["alembic", "revision", "--autogenerate", "-m", message])
    
    elif command == "upgrade":
        return run_command(["alembic", "upgrade", "head"])
    
    elif command == "downgrade":
        return run_command(["alembic", "downgrade", "-1"])
    
    elif command == "current":
        return run_command(["alembic", "current"])
    
    elif command == "history":
        return run_command(["alembic", "history", "--verbose"])
    
    elif command == "heads":
        return run_command(["alembic", "heads"])
    
    else:
        print(f"Unknown command: {command}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
