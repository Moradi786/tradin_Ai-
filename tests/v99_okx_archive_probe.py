"""Read-only public archive schema probe; no database or trading side effects."""
import datetime,urllib.request,zipfile,tempfile,shutil,csv,io
def main():
    day=datetime.datetime.now(datetime.timezone.utc).date()-datetime.timedelta(days=3)
    inst="ADA-USDT-SWAP"
    url=f"https://static.okx.com/cdn/okex/traderecords/trades/daily/{day:%Y%m%d}/{inst}-trades-{day}.zip"
    with tempfile.TemporaryFile() as tmp:
        with urllib.request.urlopen(url,timeout=30) as response:
            shutil.copyfileobj(response,tmp)
        with zipfile.ZipFile(tmp) as archive:
            names=[n for n in archive.namelist() if n.lower().endswith(".csv")]
            assert len(names)==1,names
            with archive.open(names[0]) as raw:
                reader=csv.reader(io.TextIOWrapper(raw,encoding="utf-8-sig"))
                header=next(reader)
                print("OKX archive header:",header)
                count=0
                for row in reader:
                    assert len(row)==len(header)
                    if count==0: print("First public trade:",row)
                    count+=1
                print("OKX archive trades:",count)
                assert count>0
if __name__=="__main__": main()
