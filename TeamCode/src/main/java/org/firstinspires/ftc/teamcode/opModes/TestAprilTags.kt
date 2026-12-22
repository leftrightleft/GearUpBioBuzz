package org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.opModes

import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode
import com.qualcomm.robotcore.eventloop.opmode.TeleOp
import org.firstinspires.ftc.teamcode.GerthaHardwareMap
import org.firstinspires.ftc.teamcode.hardware.RobotPose
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.hardware.PoseSet
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.GamepadState
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.RobotState

@TeleOp
class TestAprilTags: LinearOpMode() {
    lateinit var hw: GerthaHardwareMap
    lateinit var robotState: RobotState

    override fun runOpMode() {
        hw = GerthaHardwareMap(hardwareMap)
        val poseSet = PoseSet(true)
        robotState = RobotState(hw, poseSet =poseSet)
        val gamepadState = GamepadState(gamepad1, gamepad2)
        waitForStart()
        robotState.init(RobotPose(0.0, 0.0, 0.0))
        robotState.liveUpdate = true
        while(opModeIsActive()) {
            robotState.update()
            gamepadState.update()

            if (gamepadState.a1) {
                robotState.rightHive = !robotState.rightHive
            }

            telemetry.addData("rightHive", robotState.rightHive)
            telemetry.addLine("PP XYA: (%.2f %.2f)".format(robotState.ppX, robotState.ppY, robotState.ppThetaDeg))
            telemetry.addLine("Camera XY: (%.2f %.2f)".format(robotState.cameraX, robotState.cameraY))
            telemetry.update()
        }
    }
}