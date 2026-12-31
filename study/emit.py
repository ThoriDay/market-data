"""Print a file to the log as compressed text, so the study can read it back."""
import base64,lzma,sys
def emit(name,b):
    s=base64.b64encode(lzma.compress(b,preset=6)).decode()
    n=0
    for i in range(0,len(s),30000): print(f'@@{name}|{n}|{s[i:i+30000]}'); n+=1
    print(f'@@END {name}|{n}|{len(b)}',flush=True)
