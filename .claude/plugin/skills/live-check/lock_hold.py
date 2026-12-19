"""usage: python -I -S <lead plugin>/scripts/machine_lock.py python -I -S lock_hold.py livecheck-<token>

Holds this PC's machine-wide lock for a capture's Terminal settings edit (#375, spec #361; a scheme's, #431):
capture.ps1 runs it under the lead plugin's machine_lock.py, so it prints "held" only once the lock is the capture's,
then waits for its input to end. capture.ps1 closes that input once its edit is done (a -Font profile's once it is out
again), and it ends with capture.ps1's own process, a crash included, so the lock never outlives the capture. The token
names the capture to a caller waiting."""
import sys

print("held", flush=True)
sys.stdin.buffer.read()
