# On B, detached, menu stopped. G4: press to speaker, gaps and dry time as shipped. RetroArch on the real screen, SDL without one.
import json, os, signal, subprocess as sp, sys, time
L='/run/bird-lab/'; GOV='/sys/devices/system/cpu/cpufreq/policy0/scaling_governor'; r=lambda f: open(f).read().strip()
out=lambda **k: print(json.dumps(k), flush=True)
signal.signal(signal.SIGTERM, lambda *a: sys.exit(1)); gov=r(GOV); g=None
sp.run(['systemctl','stop','essway'],check=True,timeout=30)
try:
    open(GOV,'w').write('performance'); os.makedirs(L+'ra',exist_ok=True)
    c=[l for l in open('/storage/.config/retroarch/retroarch.cfg') if l.split(' = ')[0] not in ('audio_driver','audio_device','audio_out_rate','audio_latency','video_threaded','video_max_swapchain_images','config_save_on_exit','savestate_auto_save','savestate_auto_load','savefile_directory','savestate_directory')]
    LAT=sys.argv[1]
    c+=[f'{k} = "{v}"\n' for k,v in dict(audio_driver='pipewire',audio_device='',audio_out_rate='48000',audio_latency=LAT,video_threaded='false',video_max_swapchain_images='2',config_save_on_exit='false',savestate_auto_save='false',savestate_auto_load='false',savefile_directory=L+'ra',savestate_directory=L+'ra').items()]
    open(L+'ra/ra.cfg','w').writelines(c)
    env=dict(os.environ,HOME='/storage',XDG_RUNTIME_DIR='/var/run/0-runtime-dir',DRIRC_CONFIGDIR='/dev/null',PRESS_SOUND_HZ='59.95'); ra=dict(env); ra.pop('PRESS_SOUND_HZ')
    sdl=dict(env,SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='pulseaudio',SDL_GAMECONTROLLERCONFIG_FILE='/storage/.config/SDL-GameControllerDB/gamecontrollerdb.txt')
    for n in range(2):
        for name,cmd,e in (('retroarch',[L+'retroarch','-c',L+'ra/ra.cfg','-L',L+'press_sound_libretro.so','--verbose'],ra),('sdl',[L+'press-sdl','48000','0'],sdl)):
            g=sp.Popen(cmd,env=e,stdout=open(L+f'ra/{name}.log','w'),stderr=sp.STDOUT); time.sleep(4)
            q=sp.run([L+'press-sound','--presses','40','--listen','60'],env=env,capture_output=True,text=True,timeout=150)
            out(game=name,round=n,latency=LAT,rc=q.returncode,out=q.stdout.strip(),err=q.stderr[-300:],alive=g.poll() is None)
            g.terminate()
            try: g.wait(6)
            except sp.TimeoutExpired: g.kill(); g.wait()
            g=None; time.sleep(1)
except BaseException as x: out(error=repr(x))
finally:
    if g and g.poll() is None: g.kill(); g.wait()
    open(GOV,'w').write(gov); sp.run(['systemctl','start','essway'],timeout=30); print('DONE',flush=True)
