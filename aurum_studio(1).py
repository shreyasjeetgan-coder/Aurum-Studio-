"""
Aurum Studio — one Python file containing the website, backend and admin dashboard.

Install: python -m pip install flask

Set these before starting:
  ADMIN_PASSWORD = a new, unique administrator password
  SECRET_KEY = a long random secret used to sign login sessions

Run:
  Linux/macOS:
    export ADMIN_PASSWORD='your-new-password'
    export SECRET_KEY='a-long-random-secret'
    python aurum_studio.py

  Windows PowerShell:
    $env:ADMIN_PASSWORD='your-new-password'
    $env:SECRET_KEY='a-long-random-secret'
    python aurum_studio.py

Optional WhatsApp Cloud API settings:
  WHATSAPP_ACCESS_TOKEN
  WHATSAPP_PHONE_NUMBER_ID
  WHATSAPP_RECIPIENT       (international format, digits only)
  WHATSAPP_TEMPLATE_NAME   (approved template name, e.g. new_enquiry_alert)
  WHATSAPP_TEMPLATE_LANG   (default en_US)
  WHATSAPP_API_VERSION     (default v23.0; update to a supported Graph API version)

Create an approved WhatsApp template named e.g. new_enquiry_alert with four
BODY placeholders: {{1}} name, {{2}} service, {{3}} email, {{4}} message.
The recipient must have opted in to receive these alerts. WhatsApp may require
approved templates for business-initiated notifications. Credentials belong in
your host's private environment settings, never in this file or browser code.

Database: SQLite file aurum_enquiries.sqlite3 beside this script by default.
For hosting, set DATABASE_PATH to a persistent database location or use a
managed database. Do not rely on Render's temporary local filesystem for leads.
"""

import os
import re
import json
import hmac
import time
import sqlite3
import secrets
import logging
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta
from functools import wraps
from pathlib import Path

from flask import Flask, request, jsonify, session, redirect, url_for, render_template_string, abort

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
    MAX_CONTENT_LENGTH=64 * 1024,
)
app.permanent_session_lifetime = timedelta(hours=8)

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
DB_PATH = os.environ.get("DATABASE_PATH", str(Path(__file__).with_name("aurum_enquiries.sqlite3")))
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("aurum")

HTML = '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n<title>Aurum Studio | 3D and 2D websites, iOS and Android apps</title>\n<meta name="claude:search" content="Aurum Studio is a one-page 3D animated website for a web and app design studio. Visitors explore a gold-and-midnight 3D scene with a laptop, phones, a globe and orbiting rings, browse services and Silver, Gold and Platinum packages, meet the founder and send an inquiry on WhatsApp. Dark luxury style with gold accents. Also known as a web design agency landing page.">\n<script>document.documentElement.className=\'js\'</script>\n<link rel="preconnect" href="https://fonts.googleapis.com">\n<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Bodoni+Moda:wght@500;700&family=Manrope:wght@400;500;700&display=swap">\n<style>\n:root{--bg:#090c16;--pn:#11162a;--ink:#f3ecd9;--mut:#a9a38f;--g1:#f4de94;--g2:#d9b44a;--g3:#8a6508;--ln:rgba(217,180,74,.28);color-scheme:dark;box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}\n*,*::before,*::after{box-sizing:inherit;margin:0}\nhtml{scroll-behavior:smooth;scroll-padding-top:calc(70px + env(safe-area-inset-top,0px))}\nbody{background:var(--bg);color:var(--ink);font:16px/1.65 Manrope,system-ui,sans-serif;overflow-x:hidden}\nbody::before{content:"";position:fixed;inset:0 0 auto;height:env(safe-area-inset-top,0px);background:rgba(9,12,22,.88);z-index:10}\na{color:var(--g1)}\n:focus-visible{outline:2px solid var(--g1);outline-offset:3px}\n#gl{position:fixed;inset:0;width:100%;height:100%;z-index:0;pointer-events:none}\nnav{position:fixed;top:0;left:0;right:0;z-index:20;display:flex;align-items:center;justify-content:space-between;gap:14px;padding:calc(12px + env(safe-area-inset-top,0px)) 5vw 12px;background:rgba(9,12,22,.88);backdrop-filter:blur(10px);border-bottom:1px solid var(--ln)}\n.logo{font:700 24px \'Bodoni Moda\',Didot,Georgia,serif;text-decoration:none;letter-spacing:.03em}\nnav a.l{color:var(--mut);text-decoration:none;margin-right:22px;font-size:14px}nav a.l:hover{color:var(--g1)}\n.btn{display:inline-block;padding:14px 26px;border-radius:2px;border:1px solid var(--g2);font:700 15px Manrope,system-ui,sans-serif;text-decoration:none;color:var(--g1);cursor:pointer;transition:.25s;text-align:center}\n.btn:hover{background:rgba(217,180,74,.14)}\n.gold{background:linear-gradient(135deg,var(--g1),var(--g2) 50%,var(--g3));color:#171103;border-color:var(--g1);box-shadow:0 6px 26px rgba(217,180,74,.25)}\n.gold:hover{background:linear-gradient(135deg,#fff0b8,var(--g1) 50%,var(--g2));box-shadow:0 8px 34px rgba(217,180,74,.45)}\n.sm{padding:9px 18px;font-size:14px}\nh1,h2,h3{font-family:\'Bodoni Moda\',Didot,Georgia,serif;font-weight:500;line-height:1.08}\n.hero{position:relative;z-index:1;min-height:100svh;display:flex;flex-direction:column;justify-content:center;padding:120px 5vw 70px}\nh1{font-size:clamp(44px,6.2vw,92px);max-width:7em;font-weight:700;background:linear-gradient(100deg,var(--g1),var(--g2) 45%,var(--g3));-webkit-background-clip:text;background-clip:text;color:transparent}\n.hero p{max-width:430px;opacity:.88;margin:24px 0 32px;font-size:18px;text-shadow:0 2px 24px #000}\n.row{display:flex;gap:14px;flex-wrap:wrap}\n.hero>*{animation:in .9s both}.hero h1{animation-delay:.15s}.hero p{animation-delay:.4s}.hero .row{animation-delay:.6s}\n@keyframes in{from{opacity:0;transform:translateY(24px)}to{opacity:1;transform:none}}\nsection{position:relative;z-index:1;padding:100px 5vw;background:linear-gradient(180deg,rgba(9,12,22,0),rgba(9,12,22,.9) 160px)}\n.wrap{max-width:1100px;margin:0 auto}\nh2{font-size:clamp(34px,5vw,58px);max-width:14em;margin-bottom:14px}\nh2::after{content:"";display:block;width:64px;height:2px;background:var(--g2);margin-top:18px}\n.sub{color:var(--mut);max-width:520px;margin-bottom:48px}\n.svc{border-top:1px solid var(--ln)}\n.svc a{display:grid;grid-template-columns:1fr 1.4fr auto;gap:24px;align-items:center;padding:28px 0;border-bottom:1px solid var(--ln);text-decoration:none;color:inherit;transition:.25s}\n.svc a:hover{padding-left:14px;background:linear-gradient(90deg,rgba(217,180,74,.1),transparent)}\n.svc h3{font-size:clamp(26px,3.4vw,40px)}.svc p{color:var(--mut)}.svc span{color:var(--g2);font-weight:700;font-size:14px}\n.plans{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:22px}\n.plan{background:var(--pn);border:1px solid var(--ln);padding:32px 28px;display:flex;flex-direction:column;position:relative;border-radius:4px}\n.plan h3{font-size:34px;color:var(--g1)}.k{color:var(--mut);font-size:14px}\n.price{font:700 46px \'Bodoni Moda\',Didot,Georgia,serif;margin:18px 0 6px}.price small{font:500 14px Manrope,sans-serif;color:var(--mut);margin-right:6px}\n.plan ul{list-style:none;padding:0;margin:18px 0 26px;flex:1}.plan li{padding:9px 0;border-top:1px solid rgba(217,180,74,.14);color:var(--mut);font-size:15px}\n.best{border:2px solid var(--g2);background:linear-gradient(180deg,#1a1d33,var(--pn));box-shadow:0 0 70px rgba(217,180,74,.18)}\n.best::before{content:"Most popular";position:absolute;top:-13px;left:28px;background:var(--g2);color:#171103;font:700 12px Manrope,sans-serif;padding:3px 12px;border-radius:2px}\n.split{display:grid;grid-template-columns:1fr 1fr;gap:64px;align-items:start}\n.av{width:92px;height:92px;border-radius:50%;display:grid;place-items:center;font:700 34px \'Bodoni Moda\',Didot,Georgia,serif;color:#171103;background:linear-gradient(135deg,var(--g1),var(--g2),var(--g3));margin-bottom:20px}\n.split h3{font-size:34px;margin-bottom:6px}.role{color:var(--g2);font-weight:700;margin-bottom:16px}.split p{color:var(--mut);margin-bottom:14px}\nblockquote{border-left:2px solid var(--g2);padding:2px 0 2px 18px;margin:0 0 22px;color:var(--mut)}\n.cd p{margin-bottom:22px}.cd b{color:var(--ink)}\ninput,select,textarea{width:100%;background:var(--pn);border:1px solid var(--ln);color:var(--ink);padding:14px;border-radius:2px;font:inherit;margin-bottom:14px}\nfooter{position:relative;z-index:1;padding:30px 5vw 96px;color:var(--mut);font-size:13px;background:rgba(9,12,22,.92)}\n.wa{position:fixed;right:16px;bottom:calc(16px + env(safe-area-inset-bottom,0px));z-index:30;background:#25d366;color:#07240f;padding:12px 18px;border-radius:99px;font-weight:700;font-size:14px;text-decoration:none;box-shadow:0 8px 24px rgba(0,0,0,.5)}\n.nr{display:flex;align-items:center}.nl{display:flex}\n.mb{display:none;margin-left:10px;background:none;border:1px solid var(--ln);color:var(--g1);padding:9px 14px;border-radius:2px;font:700 14px Manrope,system-ui,sans-serif;cursor:pointer}\n.steps{display:grid;grid-template-columns:repeat(4,1fr);gap:28px;position:relative}\n.steps::before,.steps::after{content:"";position:absolute;left:22px;right:22px;top:22px;height:1px;background:var(--ln)}\n.steps::after{right:auto;width:calc((100% - 44px)*var(--f,0));height:2px;top:21px;background:linear-gradient(90deg,var(--g1),var(--g2))}\n.st b{position:relative;z-index:1;display:grid;place-items:center;width:44px;height:44px;border-radius:50%;background:var(--bg);border:1px solid var(--g2);color:var(--g1);font:700 18px \'Bodoni Moda\',Didot,Georgia,serif;margin-bottom:20px}\n.st h3{font-size:24px;margin-bottom:8px}.st p{color:var(--mut);font-size:15px}\n@media(max-width:800px){.logo{font-size:20px}.mb{display:block}.nl{display:none;position:absolute;top:100%;left:0;right:0;flex-direction:column;background:rgba(9,12,22,.97);border-bottom:1px solid var(--ln);padding:8px 5vw 16px}nav.open .nl{display:flex}.nl a.l{margin:0;padding:12px 0;font-size:16px;border-bottom:1px solid var(--ln)}.hero{justify-content:flex-start;padding-top:110px}.hero p{font-size:16px}.split{grid-template-columns:1fr;gap:44px}.svc a{grid-template-columns:1fr;gap:6px}.steps{grid-template-columns:1fr;gap:34px}.steps::before,.steps::after{left:22px;right:auto;top:22px;bottom:22px;width:1px;height:auto}.steps::after{width:2px;left:21px;bottom:auto;height:calc((100% - 44px)*var(--f,0))}.st{display:grid;grid-template-columns:44px 1fr;gap:18px}.st b{margin:0}}\nnav::after{content:"";position:absolute;left:0;bottom:-1px;height:2px;width:calc(var(--p,0)*100%);background:linear-gradient(90deg,var(--g1),var(--g2),var(--g3))}\n.hero{translate:0 calc(var(--h,0)*-70px);opacity:calc(1 - var(--h,0)*1.3)}\n.js .rv{opacity:0}\n.rv.in{animation:up .9s cubic-bezier(.2,.7,.2,1) var(--d,0s) both}\n.rv[data-a=l].in{animation-name:fl}.rv[data-a=r].in{animation-name:fr}.rv[data-a=z].in{animation-name:zm}\nh2.rv.in{animation-name:hd;animation-duration:1.1s}\n.js h2::after{transform:scaleX(0);transform-origin:left;transition:transform 1s .4s}.js h2.in::after{transform:none}\n@keyframes up{from{opacity:0;transform:translateY(40px)}to{opacity:1;transform:none}}\n@keyframes fl{from{opacity:0;transform:translateX(-60px)}to{opacity:1;transform:none}}\n@keyframes fr{from{opacity:0;transform:translateX(60px)}to{opacity:1;transform:none}}\n@keyframes zm{from{opacity:0;transform:perspective(900px) rotateX(16deg) translateY(50px) scale(.94)}to{opacity:1;transform:none}}\n@keyframes hd{from{opacity:0;clip-path:inset(0 0 100% 0);transform:translateY(28px)}to{opacity:1;clip-path:inset(-12px);transform:none}}\n@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}.hero>*{animation:none}.hero{translate:none;opacity:1}.js .rv{opacity:1}.rv.in{animation:none}.js h2::after{transform:none}*{transition:none!important}}\n</style>\n</head>\n<body>\n<canvas id="gl" aria-hidden="true"></canvas>\n<nav><a class="logo" href="#top">Aurum Studio</a><div class="nr"><div id="lk" class="nl"><a class="l" href="#services">Services</a><a class="l" href="#process">Process</a><a class="l" href="#pricing">Pricing</a><a class="l" href="#about">About</a><a class="l" href="#contact">Contact</a></div><a class="btn gold sm" data-w="starting a project" href="https://wa.me/918910877339">Enquire</a><button class="mb" aria-expanded="false" aria-controls="lk">Menu</button></div></nav>\n\n<header class="hero" id="top">\n<h1>Websites and apps your customers can’t ignore.</h1>\n<p>3D and 2D websites, plus iOS and Android apps, built personally by the founder.</p>\n<div class="row"><a class="btn gold" data-w="starting a project" href="https://wa.me/918910877339">Message us on WhatsApp</a><a class="btn" href="#pricing">See packages</a></div>\n</header>\n\n<section id="services"><div class="wrap">\n<h2>Everything your brand needs online</h2>\n<p class="sub">Pick one service or combine them. Each project is designed and built personally by the founder.</p>\n<div class="svc">\n<a data-w="a 3D website" href="https://wa.me/918910877339"><h3>3D websites</h3><p>Animated, interactive scenes that make visitors stop, explore and remember your brand.</p><span>Enquire on WhatsApp</span></a>\n<a data-w="a 2D website" href="https://wa.me/918910877339"><h3>2D websites</h3><p>Fast, elegant, mobile-first pages that load quickly and turn visitors into customers.</p><span>Enquire on WhatsApp</span></a>\n<a data-w="an iOS app" href="https://wa.me/918910877339"><h3>iOS apps</h3><p>Smooth, well-designed apps for iPhone and iPad.</p><span>Enquire on WhatsApp</span></a>\n<a data-w="an Android app" href="https://wa.me/918910877339"><h3>Android apps</h3><p>Dependable apps built for the Android phones your customers already use.</p><span>Enquire on WhatsApp</span></a>\n</div></div></section>\n\n<section id="process"><div class="wrap">\n<h2>How a project works</h2>\n<p class="sub">Four clear steps, with the founder in every one of them.</p>\n<div class="steps">\n<div class="st"><b>1</b><div><h3>Tell us your goal</h3><p>Message us on WhatsApp about your business, your audience and what the site or app should do.</p></div></div>\n<div class="st"><b>2</b><div><h3>See the design</h3><p>We shape the look, layout and 3D or app concept, and you review it before the build starts.</p></div></div>\n<div class="st"><b>3</b><div><h3>We build it</h3><p>Your website or app is built, tested on phones and desktops, and refined with your feedback.</p></div></div>\n<div class="st"><b>4</b><div><h3>Launch and stay in touch</h3><p>We take it live, then stay available for questions and updates.</p></div></div>\n</div></div></section>\n\n<section id="pricing"><div class="wrap">\n<h2>Premium work, clear starting prices</h2>\n<p class="sub">Every project is tailored, so message us for an exact quote.</p>\n<div class="plans">\n<div class="plan"><h3>Silver</h3><div class="k">2D website</div><div class="price"><small>from</small>₹9,999</div><ul><li>Responsive 2D website, up to 5 pages</li><li>Contact form and WhatsApp button</li><li>Basic SEO setup</li><li>1 round of revisions</li></ul><a class="btn" data-w="the Silver package" href="https://wa.me/918910877339">Choose Silver</a></div>\n<div class="plan best"><h3>Gold</h3><div class="k">3D website</div><div class="price"><small>from</small>₹24,999</div><ul><li>Custom animated 3D scene</li><li>Up to 7 sections</li><li>Optimised for phones and desktops</li><li>2 rounds of revisions</li></ul><a class="btn gold" data-w="the Gold package" href="https://wa.me/918910877339">Choose Gold</a></div>\n<div class="plan"><h3>Platinum</h3><div class="k">Website and apps</div><div class="price"><small>from</small>₹59,999</div><ul><li>3D website</li><li>iOS and Android app</li><li>Brand styling across everything</li><li>Priority support</li></ul><a class="btn" data-w="the Platinum package" href="https://wa.me/918910877339">Choose Platinum</a></div>\n</div></div></section>\n\n<section id="about"><div class="wrap">\n<h2>One founder, working directly with you</h2>\n<p class="sub">No sales team and no hand-offs. You talk to the person building your project.</p>\n<div class="split">\n<div><div class="av">SG</div><h3>Shreyasjeet Ganguly</h3><p class="role">Founder and lead developer</p>\n<p>I build professional, interactive, user-friendly websites that help businesses establish and strengthen their online presence, from the first idea to launch.</p>\n<p>My focus is front-end development, interactive web design, online branding and 3D web experiences, built with HTML, CSS and Python. I work in English, Hindi and Bengali.</p></div>\n<div><h3>Client stories</h3>\n<blockquote>“Placeholder: what the project was, and why this client chose Aurum Studio.”</blockquote>\n<blockquote>“Placeholder: the result they saw after launch.”</blockquote>\n<blockquote>“Placeholder: what it was like to work directly with the founder.”</blockquote>\n<a class="btn" data-w="becoming one of your first clients" href="https://wa.me/918910877339">Become our first client</a></div>\n</div></div></section>\n\n<section id="contact"><div class="wrap">\n<h2>Tell us about your project</h2>\n<p class="sub">Send an inquiry straight to WhatsApp, or reach out with the details below.</p>\n<div class="split">\n<div class="cd"><p><b>Phone and WhatsApp</b><br><a href="tel:+918910877339">+91 8910877339</a></p><p><b>Email</b><br><a href="mailto:shreyasjeetgan@gmail.com">shreyasjeetgan@gmail.com</a></p><p><b>Location</b><br>Kolkata, West Bengal, India, working with clients anywhere</p><a class="btn gold" data-w="starting a project" href="https://wa.me/918910877339">Message us on WhatsApp</a></div>\n<form id="enquiryForm"><input id="nm" name="name" aria-label="Your name" placeholder="Your name" autocomplete="name" required maxlength="100"><input id="em" name="email" type="email" aria-label="Your email" placeholder="Your email (optional)" maxlength="150"><select id="sv" name="service" aria-label="Service"><option>A 3D website</option><option>A 2D website</option><option>An iOS app</option><option>An Android app</option><option>A website and mobile apps</option></select><textarea id="ms" name="message" rows="4" aria-label="Your project" placeholder="Tell us about your project" required maxlength="3000"></textarea><button id="go" class="btn gold" type="submit">Send inquiry</button><p id="formStatus" role="status" aria-live="polite" style="color:var(--g1);margin-top:12px"></p></form>\n</div></div></section>\n\n<footer>© 2026 Aurum Studio. 3D and 2D websites, iOS and Android apps. <span style="float:right"><a href="/admin">Admin</a></span></footer>\n<a class="wa" data-w="starting a project" href="https://wa.me/918910877339">Chat on WhatsApp</a>\n\n<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>\n<script>\n(()=>{\nconst $=i=>document.getElementById(i),WA=\'https://wa.me/918910877339?text=\',rm=matchMedia(\'(prefers-reduced-motion:reduce)\').matches;\ndocument.querySelectorAll(\'[data-w]\').forEach(a=>{a.href=WA+encodeURIComponent(\'Hi Aurum Studio! I want to enquire about \'+a.dataset.w+\'.\');a.target=\'_blank\';a.rel=\'noopener\'});\nconst form=$(\'enquiryForm\'),status=$(\'formStatus\'),submit=$(\'go\');\nform.addEventListener(\'submit\',async ev=>{\n ev.preventDefault(); status.textContent=\'Sending your enquiry…\'; submit.disabled=true;\n const payload={name:$(\'nm\').value.trim(),email:$(\'em\').value.trim(),service:$(\'sv\').value,message:$(\'ms\').value.trim()};\n try{\n  const res=await fetch(\'/api/enquiry\',{method:\'POST\',headers:{\'Content-Type\':\'application/json\'},body:JSON.stringify(payload)});\n  const data=await res.json(); if(!res.ok) throw new Error(data.error||\'Could not send enquiry.\');\n  status.textContent=\'Thank you! Your enquiry has been received. We will contact you soon.\'; form.reset();\n }catch(err){status.textContent=err.message||\'Something went wrong. Please try again.\';}\n finally{submit.disabled=false;}\n});\nconst nv=document.querySelector(\'nav\'),de=document.documentElement,stp=document.querySelector(\'.steps\'),ix=e=>[...e.parentNode.children].indexOf(e);\nconst pr=()=>{nv.style.setProperty(\'--p\',Math.min(1,scrollY/Math.max(1,de.scrollHeight-innerHeight)));de.style.setProperty(\'--h\',Math.min(1,scrollY/innerHeight));const r=stp.getBoundingClientRect();stp.style.setProperty(\'--f\',Math.min(1,Math.max(0,(innerHeight*.85-r.top)/(r.height+innerHeight*.3))))};\naddEventListener(\'scroll\',pr,{passive:true});pr();\nconst mb=document.querySelector(\'.mb\'),cl=()=>{nv.classList.remove(\'open\');mb.setAttribute(\'aria-expanded\',\'false\')};\nmb.onclick=()=>mb.setAttribute(\'aria-expanded\',nv.classList.toggle(\'open\'));\ndocument.querySelectorAll(\'.nl a\').forEach(a=>a.addEventListener(\'click\',cl));\nconst io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add(\'in\');io.unobserve(e.target)}}),{threshold:.15,rootMargin:\'0px 0px -6% 0px\'});\n[[\'h2\',\'\',0,0],[\'.sub\',\'\',.12,0],[\'.svc a\',\'l\',0,.12],[\'.plan\',\'z\',0,.15],[\'.st\',\'\',0,.15],[\'.split>div:first-child>*\',\'l\',0,.1],[\'.split>div:last-child>*\',\'r\',0,.1]].forEach(([q,a,b,s])=>document.querySelectorAll(q).forEach(e=>{e.classList.add(\'rv\');if(a)e.dataset.a=a;e.style.setProperty(\'--d\',(b+ix(e)*s)+\'s\');io.observe(e)}));\ntry{\nconst T=THREE,cv=$(\'gl\'),R=new T.WebGLRenderer({canvas:cv,antialias:true,alpha:true});\nR.setPixelRatio(Math.min(devicePixelRatio,2));\nconst S=new T.Scene(),C=new T.PerspectiveCamera(50,1,.1,100),W=new T.Group();\nS.fog=new T.Fog(0x090c16,12,32);S.add(W,new T.AmbientLight(0xffe2a0,.7));\nconst L1=new T.PointLight(0xffd36a,2.4,40),L2=new T.PointLight(0xfff0c8,1.3,40);L1.position.set(5,5,6);L2.position.set(-6,-2,5);S.add(L1,L2);\nconst gold=new T.MeshStandardMaterial({color:0xd4af37,metalness:.6,roughness:.32,emissive:0x3a2a00}),dark=new T.MeshStandardMaterial({color:0x151a2e,metalness:.5,roughness:.45});\nconst edge=g=>new T.LineSegments(new T.EdgesGeometry(g),new T.LineBasicMaterial({color:0xf0d878}));\nconst tex=(w,h,f)=>{const c=document.createElement(\'canvas\');c.width=w;c.height=h;const x=c.getContext(\'2d\'),t=new T.CanvasTexture(c),o={t,draw:a=>{f(x,w,h,a);t.needsUpdate=true}};o.draw(0);return o};\nconst mat=o=>new T.MeshBasicMaterial({map:o.t});\nconst scr=tex(512,320,(x,w,h,a)=>{x.fillStyle=\'#090c16\';x.fillRect(0,0,w,h);const g=x.createLinearGradient(0,0,w,0);g.addColorStop(0,\'#f4de94\');g.addColorStop(1,\'#a8780c\');x.fillStyle=g;x.fillRect(0,0,w,28);x.fillStyle=\'#090c16\';x.font=\'700 14px sans-serif\';x.fillText(\'AURUM STUDIO\',14,19);x.fillStyle=g;x.font=\'700 40px Georgia,serif\';x.fillText(\'Build. Shine.\',30,105);x.fillStyle=\'#a9a38f\';x.font=\'14px sans-serif\';x.fillText(\'3D websites, iOS and Android apps\',32,132);for(let i=0;i<3;i++){const hl=Math.floor(a*1.2)%3===i;x.strokeStyle=hl?\'#f4de94\':\'#5b4a1a\';x.lineWidth=hl?3:1.5;x.strokeRect(30+i*154,170,138,110);x.fillStyle=g;x.fillRect(42+i*154,184,60,8);x.fillStyle=\'#262c47\';x.fillRect(42+i*154,204,100,6);x.fillRect(42+i*154,218,80,6)}x.fillStyle=\'rgba(244,222,148,.18)\';x.fillRect(0,(a*60)%h,w,3)});\nconst kb=tex(512,320,(x,w,h)=>{x.fillStyle=\'#0a0d19\';x.fillRect(0,0,w,h);x.fillStyle=\'rgba(212,175,55,.6)\';for(let r=0;r<5;r++)for(let c=0;c<13;c++)x.fillRect(14+c*37,16+r*34,30,26);x.strokeStyle=\'#d4af37\';x.lineWidth=2;x.strokeRect(186,196,140,100)});\nconst lap=new T.Group(),bb=new T.BoxGeometry(3.2,.1,2.1),lb=new T.BoxGeometry(3.2,2.1,.07);W.add(lap);\nlap.add(new T.Mesh(bb,dark),edge(bb));\nconst k=new T.Mesh(new T.PlaneGeometry(2.9,1.8),mat(kb));k.rotation.x=-Math.PI/2;k.position.set(0,.056,.05);lap.add(k);\nconst hg=new T.Group(),lid=new T.Mesh(lb,dark),le=edge(lb),sc=new T.Mesh(new T.PlaneGeometry(3,1.9),mat(scr));\nhg.position.set(0,.05,-1.05);hg.rotation.x=-.3;lid.position.y=le.position.y=1.05;sc.position.set(0,1.05,.04);hg.add(lid,le,sc);lap.add(hg);\nconst phone=(lbl,px,ry)=>{const g=new T.Group(),b=new T.BoxGeometry(.78,1.52,.07);g.add(new T.Mesh(b,dark),edge(b));\nconst o=tex(156,304,(x,w,h)=>{x.fillStyle=\'#090c16\';x.fillRect(0,0,w,h);const q=x.createLinearGradient(0,0,w,h);q.addColorStop(0,\'#f4de94\');q.addColorStop(1,\'#8a6508\');x.fillStyle=q;x.fillRect(12,34,w-24,96);x.fillStyle=\'#090c16\';x.font=\'700 24px sans-serif\';x.fillText(lbl,26,92);for(let i=0;i<8;i++){x.fillStyle=i%3?\'#262c47\':\'#d4af37\';x.fillRect(14+(i%4)*35,150+Math.floor(i/4)*42,29,29)}x.fillStyle=\'#d4af37\';x.fillRect(46,286,64,4)});\nconst s=new T.Mesh(new T.PlaneGeometry(.68,1.42),mat(o));s.position.z=.04;g.add(s);g.position.set(px,-.2,.9);g.rotation.y=ry;return g};\nconst ph=[phone(\'iOS\',-2.55,.45),phone(\'Android\',2.55,-.45)];W.add(...ph);\nconst ig=new T.IcosahedronGeometry(1,2),gb=new T.Group();\ngb.add(new T.Mesh(ig,new T.MeshBasicMaterial({color:0xe6c35c,wireframe:true,transparent:true,opacity:.4})),new T.Points(ig,new T.PointsMaterial({color:0xffe08a,size:.06})),new T.Mesh(new T.SphereGeometry(.55,32,32),gold));\ngb.position.set(-2.9,2,-1.4);W.add(gb);\nconst rg=[[3.7,.5,.2,.35],[4.4,1.25,-.4,-.25],[5.2,.2,.9,.18]].map(([r,rx,rz,s])=>{const p=new T.Group(),t=new T.Group(),m=new T.Mesh(new T.SphereGeometry(.09,16,16),gold);p.rotation.set(rx,0,rz);m.position.x=r;t.add(new T.Mesh(new T.TorusGeometry(r,.012,8,220),gold),m);p.add(t);W.add(p);return[t,s]});\nconst gs=[new T.OctahedronGeometry(.3),new T.TorusKnotGeometry(.2,.06,64,8),new T.BoxGeometry(.4,.4,.4),new T.DodecahedronGeometry(.3),new T.TetrahedronGeometry(.32)];\nconst fl=[...Array(18)].map((_,i)=>{const g=gs[i%5],m=new T.Mesh(g,i%3?gold:dark),a=i*2.4,r=4.5+Math.random()*4;m.add(edge(g));m.position.set(Math.cos(a)*r,(Math.random()-.5)*8,Math.sin(a)*r*.5-4);m.userData={s:.3+Math.random()*.7,o:Math.random()*6};S.add(m);return m});\nconst N=800,pa=new Float32Array(N*3);for(let i=0;i<N*3;i++)pa[i]=(Math.random()-.5)*24;\nconst pg=new T.BufferGeometry();pg.setAttribute(\'position\',new T.BufferAttribute(pa,3));\nconst pts=new T.Points(pg,new T.PointsMaterial({color:0xe6c35c,size:.05,transparent:true,opacity:.8}));S.add(pts);\nconst gr=new T.GridHelper(40,40,0xd9b44a,0x3a2f10);gr.position.y=-4.2;gr.material.transparent=true;gr.material.opacity=.28;S.add(gr);\nlet mx=0,my=0,sp=0,f=0,ps=scrollY,vel=0;const mv=rm?0:1,ck=new T.Clock();\naddEventListener(\'pointermove\',e=>{if(!rm){mx=e.clientX/innerWidth-.5;my=e.clientY/innerHeight-.5}});\nconst sc2=()=>{sp=Math.min(1,scrollY/Math.max(1,document.documentElement.scrollHeight-innerHeight))};addEventListener(\'scroll\',sc2,{passive:true});sc2();\nconst rs=()=>{const w=innerWidth,h=innerHeight,d=w>900;R.setSize(w,h,false);C.aspect=w/h;C.fov=d?50:66;C.updateProjectionMatrix();W.position.set(d?2.4:0,d?-.2:-2.1,0);W.scale.setScalar(d?1:Math.min(1,w/620))};\naddEventListener(\'resize\',rs);rs();C.position.set(0,.7,9);\n(function loop(){requestAnimationFrame(loop);const t=ck.getElapsedTime()*mv;\nlap.rotation.y=Math.sin(t*.4)*.25+mx*.6-sp*2.4;lap.position.y=-1+Math.sin(t*1.2)*.06;W.rotation.y=sp*1.2;\nC.position.x+=(mx*1.4-C.position.x)*.05;C.position.y+=(.7-my*.9-sp*1.5-C.position.y)*.05;C.position.z+=(9+sp*5-C.position.z)*.05;C.lookAt(0,-sp*1.2,0);\nvel+=(Math.abs(scrollY-ps)-vel)*.12;ps=scrollY;const bo=1+Math.min(vel,50)*.12*mv;\nrg.forEach(([r,s])=>{r.rotation.z+=s*.02*mv*bo;r.parent.scale.setScalar(1+sp*.5)});\ngb.rotation.y+=.008*mv*bo;gb.rotation.x=Math.sin(t*.3)*.4;gb.position.set(-2.9+sp*3.6,2-sp*3.2,-1.4+sp*2.5);gb.scale.setScalar(1+sp*.6);\nph.forEach((p,i)=>{const d=i?1:-1;p.position.x=d*(2.55+sp*2.2);p.rotation.y=-d*(.45+sp*1.4)});\nfl.forEach(m=>{const u=m.userData;m.rotation.x+=.004*u.s*mv*bo;m.rotation.y+=.007*u.s*mv*bo;m.position.y+=Math.sin(t*u.s+u.o)*.003*mv});\ngr.position.z=(t*.5)%1;pts.rotation.y+=.0006*mv*bo;pts.rotation.x=sp*.6;cv.style.opacity=Math.max(.3,1-sp*1.8);\nif(f++%4===0)scr.draw(t);R.render(S,C)})();\n}catch(e){$(\'gl\').style.display=\'none\'}\n})();\n</script>\n</body>\n</html>\n'

def db():
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with db() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS enquiries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT,
                service TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'New'
            )
        """)
        con.execute("CREATE INDEX IF NOT EXISTS idx_enquiries_created ON enquiries(created_at DESC)")

# Initialise the database on import too, so production WSGI servers such as Gunicorn work.
init_db()

def admin_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("admin_authenticated"):
            if request.path.startswith("/api/admin"):
                return jsonify({"error": "Please log in again."}), 401
            return redirect(url_for("admin"))
        return fn(*args, **kwargs)
    return wrapped

def send_whatsapp_alert(enquiry):
    token = os.environ.get("WHATSAPP_ACCESS_TOKEN")
    phone_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID")
    recipient = os.environ.get("WHATSAPP_RECIPIENT")
    template = os.environ.get("WHATSAPP_TEMPLATE_NAME")
    if not all((token, phone_id, recipient, template)):
        log.info("WhatsApp alert skipped: Cloud API settings are incomplete.")
        return False

    version = os.environ.get("WHATSAPP_API_VERSION", "v23.0")
    language = os.environ.get("WHATSAPP_TEMPLATE_LANG", "en_US")
    params = [
        {"type": "text", "text": enquiry["name"][:100]},
        {"type": "text", "text": enquiry["service"][:100]},
        {"type": "text", "text": (enquiry.get("email") or "Not provided")[:150]},
        {"type": "text", "text": enquiry["message"][:900]},
    ]
    payload = {
        "messaging_product": "whatsapp",
        "to": recipient,
        "type": "template",
        "template": {
            "name": template,
            "language": {"code": language},
            "components": [{"type": "body", "parameters": params}],
        },
    }
    url = f"https://graph.facebook.com/{version}/{phone_id}/messages"
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as response:
            response.read()
        log.info("WhatsApp notification accepted by API.")
        return True
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as exc:
        log.warning("WhatsApp notification failed: %s", str(exc)[:400])
        return False

@app.get("/")
def home():
    return render_template_string(HTML)

@app.post("/api/enquiry")
def create_enquiry():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip()
    service = str(data.get("service", "")).strip()
    message = str(data.get("message", "")).strip()
    allowed = {
        "A 3D website", "A 2D website", "An iOS app",
        "An Android app", "A website and mobile apps"
    }
    if not name or len(name) > 100 or not message or len(message) > 3000:
        return jsonify({"error": "Please enter your name and a project message."}), 400
    if email and (len(email) > 150 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)):
        return jsonify({"error": "Please enter a valid email address."}), 400
    if service not in allowed:
        return jsonify({"error": "Please select a valid service."}), 400

    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with db() as con:
        cur = con.execute(
            "INSERT INTO enquiries(name,email,service,message,created_at) VALUES(?,?,?,?,?)",
            (name, email, service, message, created_at),
        )
        enquiry_id = cur.lastrowid
    enquiry = {"id": enquiry_id, "name": name, "email": email, "service": service, "message": message}
    wa_sent = send_whatsapp_alert(enquiry)
    return jsonify({"ok": True, "whatsapp_alert_sent": wa_sent}), 201

LOGIN_HTML = r"""
<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Aurum Studio | Admin</title><link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Bodoni+Moda:wght@500;700&family=Manrope:wght@400;500;700&display=swap" rel="stylesheet">
<style>
:root{--bg:#090c16;--pn:#11162a;--ink:#f3ecd9;--mut:#a9a38f;--g1:#f4de94;--g2:#d9b44a;--ln:rgba(217,180,74,.28)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 Manrope,sans-serif;padding:24px}
.wrap{max-width:1050px;margin:40px auto}.brand,h1,h2,h3{font-family:'Bodoni Moda',Georgia,serif}.brand{font-size:28px;color:var(--g1);text-decoration:none}
h1{font-size:42px;font-weight:500;margin:22px 0 8px}p,.muted{color:var(--mut)}
.panel{background:var(--pn);border:1px solid var(--ln);padding:24px;border-radius:5px;margin:18px 0}
input{width:100%;padding:14px;background:#090c16;border:1px solid var(--ln);color:var(--ink);font:inherit;margin:10px 0 16px}
button{background:linear-gradient(135deg,var(--g1),var(--g2));border:1px solid var(--g1);color:#171103;padding:12px 20px;font-weight:700;cursor:pointer}
a{color:var(--g1)}.error{color:#ff9b9b}
@media(max-width:600px){body{padding:14px}.wrap{margin:15px auto}h1{font-size:34px}.panel{padding:17px}}
</style></head><body><main class="wrap"><a class="brand" href="/">Aurum Studio</a>
<h1>Administrator access</h1><p>Private enquiry management dashboard.</p>
<div class="panel"><form method="post" action="/admin/login"><label for="password">Administrator password</label>
<input id="password" name="password" type="password" autocomplete="current-password" required>
<button type="submit">Log in securely</button></form>
{% if error %}<p class="error">{{error}}</p>{% endif %}
{% if not configured %}<p class="error">Set the ADMIN_PASSWORD environment variable on the server before logging in.</p>{% endif %}
</div></main></body></html>
"""

DASHBOARD_HTML = r"""
<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Aurum Studio | Enquiries</title><link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Bodoni+Moda:wght@500;700&family=Manrope:wght@400;500;700&display=swap" rel="stylesheet">
<style>
:root{--bg:#090c16;--pn:#11162a;--ink:#f3ecd9;--mut:#a9a38f;--g1:#f4de94;--g2:#d9b44a;--ln:rgba(217,180,74,.28)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 Manrope,sans-serif;padding:24px}
.wrap{max-width:1100px;margin:30px auto}.brand,h1,h2,h3{font-family:'Bodoni Moda',Georgia,serif}.brand{font-size:28px;color:var(--g1);text-decoration:none}
h1{font-size:42px;font-weight:500;margin:20px 0 8px}p,.muted{color:var(--mut)}
.panel,.item{background:var(--pn);border:1px solid var(--ln);padding:22px;border-radius:5px;margin:16px 0}
.row{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px}
.stat{border:1px solid var(--ln);padding:16px}.stat strong{font:32px 'Bodoni Moda',Georgia,serif;color:var(--g1)}
.item h3{font-size:24px;margin:0 0 8px}.meta{font-size:13px;color:var(--g2)}.message{white-space:pre-wrap;overflow-wrap:anywhere}
button,select{background:#090c16;color:var(--g1);border:1px solid var(--g2);padding:9px 13px;font:inherit;cursor:pointer}
button.gold{background:linear-gradient(135deg,var(--g1),var(--g2));color:#171103;font-weight:700}
a{color:var(--g1)}.empty{padding:30px;text-align:center;color:var(--mut)}
@media(max-width:600px){body{padding:14px}.wrap{margin:12px auto}h1{font-size:34px}.panel,.item{padding:16px}}
</style></head><body><main class="wrap"><div class="row"><a class="brand" href="/">Aurum Studio</a><form method="post" action="/admin/logout"><button>Log out</button></form></div>
<h1>Enquiry dashboard</h1><p>Only signed-in administrators can see these submissions.</p>
<div class="grid"><div class="stat"><span class="muted">Total enquiries</span><br><strong>{{total}}</strong></div>
<div class="stat"><span class="muted">New enquiries</span><br><strong>{{new_count}}</strong></div>
<div class="stat"><span class="muted">Contact requests today</span><br><strong>{{today}}</strong></div></div>
{% for e in enquiries %}
<article class="item"><div class="row"><h3>#{{e.id}} · {{e.name}}</h3><span class="meta">{{e.status}} · {{e.created_at}}</span></div>
<p><b>Service:</b> {{e.service}}<br><b>Email:</b> {{e.email or 'Not provided'}}</p>
<p class="message">{{e.message}}</p><div class="row">
<form method="post" action="/admin/status/{{e.id}}"><select name="status"><option {% if e.status=='New' %}selected{% endif %}>New</option><option {% if e.status=='Contacted' %}selected{% endif %}>Contacted</option><option {% if e.status=='Completed' %}selected{% endif %}>Completed</option></select> <button class="gold">Update status</button></form>
{% if e.email %}<a href="mailto:{{e.email}}">Email customer</a>{% endif %}</div></article>
{% else %}<div class="panel empty">No enquiries received yet.</div>{% endfor %}
</main></body></html>
"""

@app.get("/admin")
def admin():
    if session.get("admin_authenticated"):
        return redirect(url_for("dashboard"))
    return render_template_string(LOGIN_HTML, error=None, configured=bool(ADMIN_PASSWORD))

@app.post("/admin/login")
def admin_login():
    if not ADMIN_PASSWORD:
        return render_template_string(LOGIN_HTML, error="Administrator password is not configured.", configured=False), 503
    supplied = request.form.get("password", "")
    if hmac.compare_digest(supplied.encode("utf-8"), ADMIN_PASSWORD.encode("utf-8")):
        session.clear()
        session["admin_authenticated"] = True
        session.permanent = True
        return redirect(url_for("dashboard"))
    time.sleep(0.6)
    return render_template_string(LOGIN_HTML, error="Incorrect password.", configured=True), 401

@app.post("/admin/logout")
@admin_required
def admin_logout():
    session.clear()
    return redirect(url_for("admin"))

@app.get("/admin/dashboard")
@admin_required
def dashboard():
    with db() as con:
        rows = con.execute("SELECT * FROM enquiries ORDER BY id DESC LIMIT 200").fetchall()
        total = con.execute("SELECT COUNT(*) FROM enquiries").fetchone()[0]
        new_count = con.execute("SELECT COUNT(*) FROM enquiries WHERE status='New'").fetchone()[0]
        today = con.execute(
            "SELECT COUNT(*) FROM enquiries WHERE substr(created_at,1,10)=?",
            (datetime.now(timezone.utc).date().isoformat(),)
        ).fetchone()[0]
    return render_template_string(DASHBOARD_HTML, enquiries=rows, total=total, new_count=new_count, today=today)

@app.post("/admin/status/<int:enquiry_id>")
@admin_required
def update_status(enquiry_id):
    status = request.form.get("status", "")
    if status not in {"New", "Contacted", "Completed"}:
        abort(400)
    with db() as con:
        con.execute("UPDATE enquiries SET status=? WHERE id=?", (status, enquiry_id))
    return redirect(url_for("dashboard"))

@app.get("/health")
def health():
    return jsonify({"status": "ok"})

if __name__ == "__main__":
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS enquiries (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT,
            service TEXT NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'New')""")
        con.execute("CREATE INDEX IF NOT EXISTS idx_enquiries_created ON enquiries(created_at DESC)")
    if not ADMIN_PASSWORD:
        log.warning("ADMIN_PASSWORD is not set; administrator login is disabled.")
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
