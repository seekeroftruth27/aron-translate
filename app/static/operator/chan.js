// The page's one socket to the server (V3-DESIGN.md §6, static/shared/channel.js): what the
// server tells this page, and the commands this page sends. loadCaps opens it once the page
// knows what the server offers. It imports nothing of the page's, so a module may add its
// handlers as it loads.
import {Channel} from '../shared/channel.js';

export const chan=new Channel({url:(location.protocol==='https:'?'wss':'ws')+'://'+location.host+'/ws',
                               topics:['status','settings','attendant','mic','voice','log','transcript']});
