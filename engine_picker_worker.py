"""Private macOS file-picker process: Tk and SDL must not share NSApplication."""
import argparse
import json
from pathlib import Path


def main(argv=None):
    parser=argparse.ArgumentParser()
    parser.add_argument('--result',required=True)
    parser.add_argument('--directory',required=True)
    parser.add_argument('--initial-file',default='')
    parser.add_argument('--probe',action='store_true')
    args=parser.parse_args(argv)
    root=None
    try:
        import tkinter as tk
        from tkinter import filedialog
        root=tk.Tk();root.withdraw();root.update_idletasks()
        data={'tk_version':str(root.tk.call('info','patchlevel'))}
        if args.probe:
            data['probe']='passed';data['path']=''
        else:
            root.attributes('-topmost',True)
            data['path']=filedialog.askopenfilename(parent=root,title='Select UCI chess engine executable',
                initialdir=args.directory,initialfile=args.initial_file,filetypes=[('Executable files','*'),('All files','*')])
        Path(args.result).write_text(json.dumps(data),encoding='utf-8')
        return 0
    except Exception as error:
        Path(args.result).write_text(json.dumps({'error':str(error)}),encoding='utf-8')
        return 1
    finally:
        if root is not None:root.destroy()


if __name__=='__main__':raise SystemExit(main())
