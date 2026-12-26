-- A made-up scene for comparing two builds of Box64: LuaJIT, floating point, physics, textures, a shader, text and sound. Every picture depends only on its number.
local ffi=require 'ffi'; local home=os.getenv('ZZBOX')..'/'; local f0,n=love.timer.getTime(),0
local log=io.open(home..'run.txt','w'); local function say(s) log:write(string.format('%.3f ',love.timer.getTime()-f0)..s..'\n'); log:flush() end
local B,world,balls,img,data,sh,src,canvas,font={},nil,{},nil,nil,nil,nil,nil,nil; local work,slow,last,sum={},0,nil,0; local seed=12345
local function rnd() seed=(seed*16807)%2147483647; return seed/2147483647 end
local P=ffi.new('struct { double x,y,z,vx,vy,vz; }[?]',160)
function love.load()
  say('load '..love.getVersion()..' '..table.concat({love.graphics.getRendererInfo()},' | ')..' jit '..tostring(jit.status())..' '..jit.arch)
  for i=0,159 do P[i].x,P[i].y,P[i].z=rnd()*2-1,rnd()*2-1,rnd()*2-1 end
  world=love.physics.newWorld(0,300,true); local g=love.physics.newBody(world,360,470,'static'); love.physics.newFixture(g,love.physics.newRectangleShape(720,20))
  for i=1,60 do local b=love.physics.newBody(world,rnd()*680+20,rnd()*300,'dynamic'); local x=love.physics.newFixture(b,love.physics.newCircleShape(8+rnd()*8),1); x:setRestitution(.6); balls[i]={b,x:getShape():getRadius()} end
  data=love.image.newImageData(128,128); img=love.graphics.newImage(data); canvas=love.graphics.newCanvas(720,480); font=love.graphics.newFont(20)
  sh=love.graphics.newShader('extern number t; vec4 effect(vec4 c,Image x,vec2 u,vec2 s){ vec4 p=Texel(x,u); return vec4(p.rgb*(0.75+0.25*sin(t+u.x*12.0)),p.a)*c; }')
  src=love.audio.newQueueableSource(44100,16,1,8)
end
local phase=0
local function compute()
  for i=0,159 do local a=P[i]; local ax,ay,az=0,0,0
    for j=0,159 do local b=P[j]; local dx,dy,dz=b.x-a.x,b.y-a.y,b.z-a.z; local q=1/math.sqrt(dx*dx+dy*dy+dz*dz+.05); q=q*q*q; ax=ax+dx*q; ay=ay+dy*q; az=az+dz*q end
    a.vx=a.vx+ax*1e-5; a.vy=a.vy+ay*1e-5; a.vz=a.vz+az*1e-5 end
  for i=0,159 do local a=P[i]; a.x=a.x+a.vx; a.y=a.y+a.vy; a.z=a.z+a.vz end
  local p=ffi.cast('uint8_t*',data:getPointer()); for y=0,127 do for x=0,127 do local k=(y*128+x)*4; local v=math.floor(love.math.noise(x*.05,y*.05,n*.02)*255); p[k]=v; p[k+1]=bit.bxor(v,x); p[k+2]=(v*3+y)%256; p[k+3]=255 end end
  local t={}; for i=1,300 do t[i]=string.format('%05d',(i*7919+n)%10007) end; table.sort(t); sum=(sum*31+tonumber(t[150]))%1000003
  world:update(1/60)
end
function love.update()
  local a=love.timer.getTime(); compute()
  while src:getFreeBufferCount()>0 do local s=love.sound.newSoundData(1024,44100,16,1); for i=0,1023 do phase=(phase+440/44100)%1; s:setSample(i,math.sin(phase*math.pi*2)*.2) end; src:queue(s) end
  if not src:isPlaying() then src:play() end
  work.u=love.timer.getTime()-a
end
function love.draw()
  local a=love.timer.getTime(); love.graphics.setCanvas(canvas); love.graphics.clear(.05,.08,.15); sh:send('t',n*.03); love.graphics.setShader(sh); love.graphics.draw(img,0,0,0,720/128,480/128); love.graphics.setShader()
  for i,b in ipairs(balls) do love.graphics.setColor(i/60,1-i/60,.6); love.graphics.circle('fill',b[1]:getX(),b[1]:getY(),b[2]) end
  love.graphics.setColor(1,1,1); for i=0,159 do local q=300/(P[i].z+4); love.graphics.draw(img,360+P[i].x*q,200+P[i].y*q,i+n*.01,.08,.08,64,64) end
  love.graphics.setFont(font); love.graphics.print('BOX TEST '..n..'  '..sum,20,20); love.graphics.setCanvas(); love.graphics.draw(canvas)
  if n==0 then say('first picture') end
  if n==300 or n==1200 then local k=n; love.graphics.captureScreenshot(function(d) local h=io.open(home..'pic'..k..'.png','wb'); h:write(d:encode('png'):getString()); h:close(); say('picture '..k) end) end
  n=n+1; slow=math.max(slow,work.u); work.n=(work.n or 0)+1; work.s=(work.s or 0)+work.u; work.d=(work.d or 0)+love.timer.getTime()-a
  local t=love.timer.getTime(); last=last or t
  if t-last>=5 then say(string.format('frames %d in %.3f update %.3f ms draw %.3f ms worst update %.3f ms sum %d frame %d',work.n,t-last,work.s/work.n*1000,work.d/work.n*1000,slow*1000,sum,n)); work.n,work.s,work.d,slow,last=0,0,0,0,t end
end
function love.quit()
  local h=io.open(home..'save.new','wb'); local w=io.open(home..'number'):read('*l'); for i=0,9 do h:write((w..' piece '..i..'\n'):rep(2000)); h:flush(); love.timer.sleep(.05) end; h:close(); os.rename(home..'save.new',home..'save.bin'); say('saved'); return false
end
