"""Fetch only the requested official rank emblem from Riot's public ZIP by ranges."""
import http.client
import re
import ssl
import struct
import threading
import time
import zlib
from item_assets import _item_png_valid
from ranked_cache import TIERS

HOST='static.developer.riotgames.com'
PATH='/docs/lol/ranked-emblems-latest.zip'
NAMES={tier:'Ranked Emblems Latest/Rank='+tier.title()+'.png' for tier in TIERS}

class EmblemError(Exception): pass

class RankedEmblems:
    def __init__(self, storage, fetch=None):
        self.storage=storage; self.fetch=fetch or self._range; self.lock=threading.Lock(); self.retry={}
    @staticmethod
    def _range(spec, limit):
        conn=http.client.HTTPSConnection(HOST,timeout=8,context=ssl.create_default_context())
        try:
            conn.request('GET',PATH,headers={'Range':spec,'Accept-Encoding':'identity'})
            response=conn.getresponse(); content=response.getheader('Content-Range','')
            match=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',content)
            if response.status!=206 or not match: raise EmblemError('Leitura parcial indisponível.')
            start,end,total=map(int,match.groups())
            if end<start or end-start+1>limit or end>=total: raise EmblemError('Resposta parcial inválida.')
            data=response.read(limit+1)
            if len(data)!=end-start+1: raise EmblemError('Resposta parcial incompleta.')
            return data,start,total
        except (OSError,http.client.HTTPException,ValueError): raise EmblemError('Emblema indisponível.') from None
        finally:conn.close()
    def image(self,tier):
        if tier not in NAMES: raise EmblemError('Tier inválido.')
        name='rank-emblem-'+tier.lower()+'.png'
        with self.lock:
            data=self.storage._read(name,1_000_000)
            if data and _item_png_valid(data,max_dimension=1024): return data,'image/png'
            if time.monotonic() < self.retry.get(tier,0): raise EmblemError('Emblema indisponível.')
            try:
                tail,start,total=self.fetch('bytes=-131072',131072)
                end=tail.rfind(b'PK\x05\x06')
                if end<0 or end+22>len(tail): raise EmblemError('Índice indisponível.')
                _,disk,cd_disk,on_disk,count,size,offset,comment=struct.unpack_from('<4s4H2LH',tail,end)
                if disk or cd_disk or on_disk!=count or count>100 or size>65536 or offset+size>total or offset<start: raise EmblemError('Índice inválido.')
                pos=offset-start; stop=pos+size; entry=None
                for _ in range(count):
                    if pos+46>stop or tail[pos:pos+4]!=b'PK\x01\x02':raise EmblemError('Entrada inválida.')
                    h=struct.unpack_from('<4s6H3I5H2I',tail,pos); n,e,c=h[10:13]
                    if pos+46+n+e+c>stop:raise EmblemError('Entrada incompleta.')
                    filename=tail[pos+46:pos+46+n].decode('utf-8')
                    if filename==NAMES[tier]: entry=h
                    pos+=46+n+e+c
                if entry is None or pos!=stop:raise EmblemError('Emblema não encontrado.')
                flags,method,crc,compressed,expanded,local=entry[3],entry[4],entry[7],entry[8],entry[9],entry[16]
                if flags&1 or method not in (0,8) or not 0<compressed<=1_000_000 or not 0<expanded<=1_000_000:raise EmblemError('Emblema inválido.')
                # Local header and compressed payload only; do not fetch other entries.
                header,head_start,_=self.fetch(f'bytes={local}-{local+29}',30)
                if head_start!=local or len(header)!=30 or header[:4]!=b'PK\x03\x04':raise EmblemError('Cabeçalho inválido.')
                local_header=struct.unpack('<4s5H3I2H',header)
                payload_start=local+30+local_header[9]+local_header[10]
                payload,payload_offset,_=self.fetch(f'bytes={payload_start}-{payload_start+compressed-1}',compressed)
                if payload_offset!=payload_start or len(payload)!=compressed:raise EmblemError('Conteúdo incompleto.')
                if method==8:
                    decoder=zlib.decompressobj(-15);data=decoder.decompress(payload,expanded+1)
                    if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:raise EmblemError('Compressão inválida.')
                else:data=payload
                if len(data)!=expanded or zlib.crc32(data)!=crc or not _item_png_valid(data,max_dimension=1024):raise EmblemError('Imagem inválida.')
                self.storage._persist(name,data)
                return data,'image/png'
            except (OSError,ValueError,UnicodeError,struct.error,zlib.error,EmblemError):
                self.retry[tier]=time.monotonic()+300
                raise EmblemError('Emblema indisponível.') from None
