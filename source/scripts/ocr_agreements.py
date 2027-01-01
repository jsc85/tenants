"""Text recognition for downloaded county documents: python ocr_agreements.py FOLDER [--watch]. One text file per page, resumes."""
import glob,os,subprocess,sys,time,tempfile
d=sys.argv[1]; w='--watch' in sys.argv; idle=0
while True:
    n=0
    for f in sorted(glob.glob(d+'/*.pdf')):
        o=d+'/ocr/'+os.path.basename(f)[:-4]
        if os.path.exists(o+'/done') or time.time()-os.path.getmtime(f)<5: continue
        os.makedirs(o,exist_ok=True)
        with tempfile.TemporaryDirectory() as t:
            subprocess.run(['pdftoppm','-r','150','-gray','-png','-l','25',f,t+'/p'],check=True)
            for g in sorted(glob.glob(t+'/*.png')):
                subprocess.run(['tesseract',g,o+'/'+os.path.basename(g)[:-4],'--psm','6'],stderr=subprocess.DEVNULL,env=dict(os.environ,OMP_THREAD_LIMIT='1'))
        open(o+'/done','w').close(); n+=1; print(os.path.basename(f),flush=True)
    idle=0 if n else idle+1
    if not w or idle>60: break
    if not n: time.sleep(20)
