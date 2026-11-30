"""Exercise the compiled native application and its real engine transport."""
import json
import os
from pathlib import Path
import sys
import time
import types
from unittest.mock import patch


def verify_window(game,out):
    """Create only owned windows on the remote runner's real/virtual display."""
    import pygame
    try:
        assert pygame.display.get_driver()!='dummy'
        if sys.platform=='darwin':
            from platform_support import macos_engine_picker
            data=macos_engine_picker(out,probe=True)
            assert data['probe']=='passed'
            version=data['tk_version']
        else:
            import tkinter
            root=tkinter.Tk();root.withdraw();root.update_idletasks()
            version=root.tk.call('info','patchlevel');root.destroy()
        game.layout_buttons(game.get_layout()[1])
        for _ in range(20):
            pygame.event.pump();game.draw_game();time.sleep(.025)
        pygame.image.save(game.screen,str(out/'native-window.png'))
        (out/'native-window.json').write_text(json.dumps({'status':'passed','video_driver':pygame.display.get_driver(),
            'tk_version':version,'native_window_created':True,'picker_toolkit_loaded':True,'user_computer_used':False},indent=2),encoding='utf-8')
    finally:
        game.stop_stockfish();game.analysis_pool.shutdown(wait=True,cancel_futures=True);pygame.quit()


def verify(game,out,restart=False):
    import chess
    import pygame
    import chess_preferences
    report={"application":game.APP_TITLE,"platform":sys.platform,"status":"running","checks":[]}
    def passed(name,**details):
        report['checks'].append({'name':name,'status':'passed',**details})
        print('PASS:',name,flush=True)
    try:
        assert chess_preferences.settings_path()==out/'settings.json'
        assert game.game_clock.mode=='Off'
        if restart:
            assert game.elo_slider.elo()==2400
            passed('Native executable restored saved ELO 2400 in a new process')
            report['status']='passed'
            (out/'restart.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
            return
        assert game.elo_slider.elo()==900
        passed('Fresh native profile defaults to ELO 900 with clocks Off')
        icon=pygame.image.load(game.APP_ICON_PATH)
        assert icon.get_size()==(256,256)
        assert pygame.image.tobytes(game.APP_ICON,'RGBA')==pygame.image.tobytes(icon,'RGBA')
        passed('Compiled app window uses the approved Ivory King icon')
        font=game.get_fonts(80)[0]
        assert all(m is not None for m in font.metrics('♔♕♖♗♘♙♚♛♜♝♞♟'))
        passed('Bundled font renders all twelve chess pieces')
        engine=Path(sys.argv[sys.argv.index('--engine-fixture')+1]).resolve()
        assert os.access(engine,os.X_OK)
        with patch.object(game,'choose_engine_executable_dialog',return_value=str(engine)):
            assert game.cycle_engine_mode()
        assert game.stockfish_engine.id['name']=='Resource UCI Test Engine'
        assert str(engine) in game.find_uci_engine_candidates()
        end=time.monotonic()+12
        while game.current_hint() is None:
            game.poll_analysis();assert time.monotonic()<end;time.sleep(.01)
        assert game.current_hint().move in game.board.legal_moves
        passed('Native executable discovers engine, uses resource cwd, completes UCI handshake and legal hint')
        game.cycle_engine_mode()
        assert not game.engine_requested
        assert game.load_last_engine_path()==str(engine)
        passed('Built-In remains selectable and remembers the external engine')
        context=types.ModuleType('native_test_context')
        context.chess=chess;context.pygame=pygame;context.OUTPUT=out;context.REPORT=report;context.passed=passed
        sys.modules['native_test_context']=context
        import native_ui_checks
        native_ui_checks.verify(game)
        game.elo_slider.value=game.elo_to_slider(2400)
        game.persist_difficulty()
        assert json.loads((out/'settings.json').read_text(encoding='utf-8'))['elo']==2400
        passed('Native UI persists ELO 2400 for the next launch')
        report['status']='passed'
        report['video_driver']=pygame.display.get_driver()
        (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    except Exception:
        import traceback
        report['status']='failed';report['error']=traceback.format_exc()
        (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        raise
    finally:
        game.stop_stockfish()
        game.analysis_pool.shutdown(wait=True,cancel_futures=True)
        pygame.quit()
